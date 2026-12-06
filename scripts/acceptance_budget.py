"""Atomic conservative reservation ledger for explicitly budgeted Gemini acceptance.

Call instrumentation is confined to acceptance; ordinary application behavior is
unchanged. Failed requests retain the reservation because billing is uncertain.
"""
from contextlib import contextmanager
from datetime import date,datetime,timezone
from decimal import Decimal
import fcntl
import hashlib
import json
import os
from pathlib import Path
import tempfile
from unittest.mock import patch

INPUT=Decimal('.75');OUTPUT=Decimal('3.75')
PRICE_URL='https://cloud.google.com/gemini-enterprise-agent-platform/generative-ai/pricing'


def price(nin,nout):
    if min(nin,nout)<0:raise ValueError('Token counts must be nonnegative.')
    return (Decimal(nin)*INPUT+Decimal(nout)*OUTPUT)/Decimal(1000000)


def atomic(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',dir=path.parent,delete=False) as f:
        json.dump(data,f,indent=2);f.write('\n');temp=f.name
    os.replace(temp,path)


class AcceptanceBudget:
    def __init__(self,path,limit):
        self.path=Path(path);self.limit=Decimal(str(limit))
        if not self.limit.is_finite() or not 0<self.limit<=1:raise ValueError('Choose an explicitly authorized acceptance limit of at most $1.')

    @contextmanager
    def locked(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.path.with_suffix('.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            try:
                data=json.loads(self.path.read_text()) if self.path.exists() else {'limit_usd':str(self.limit),'reserved_or_spent_usd':'0','requests':[],
                    'pricing_url':PRICE_URL,'pricing_checked_date':'2026-12-03','price_valid_through':'2026-12-31','scope':'Separately authorized product acceptance; excludes earlier data processing.'}
                if Decimal(data['limit_usd'])!=self.limit:raise ValueError('Existing acceptance budget has a different limit; never reset its ledger.')
                yield data
                atomic(self.path,data)
            finally:fcntl.flock(lock,fcntl.LOCK_UN)

    def reserve(self,kwargs):
        if date.today()>date(2026,12,31):raise ValueError('Reverify Gemini pricing before another paid acceptance call.')
        if kwargs.get('model')!='gemini-3.8-flash':raise ValueError('This acceptance budget only prices the pinned Gemini model.')
        cfg=kwargs['config'];cfg=cfg.model_dump(mode='json',exclude_none=True) if hasattr(cfg,'model_dump') else cfg
        maxout=cfg.get('max_output_tokens')
        if type(maxout) is not int or not 1<=maxout<=4096:raise ValueError('An explicit bounded output is required.')
        encoded=json.dumps({'contents':kwargs.get('contents'),'config':cfg},ensure_ascii=False,default=str).encode()
        # UTF-8 byte count exceeds the text-token count for this request; include
        # schema/system content and extra allowance for API framing.
        bound=len(encoded)+4096;reserved=price(bound,maxout)
        with self.locked() as d:
            if Decimal(d['reserved_or_spent_usd'])+reserved>self.limit:raise RuntimeError('Acceptance budget limit reached before dispatch; no model request sent.')
            index=len(d['requests']);d['requests'].append({'index':index,'status':'reserved','request_sha256':hashlib.sha256(encoded).hexdigest(),
                'input_token_upper_bound':bound,'max_output_tokens':maxout,'reserved_usd':str(reserved),'started_utc':datetime.now(timezone.utc).isoformat()})
            d['reserved_or_spent_usd']=str(Decimal(d['reserved_or_spent_usd'])+reserved)
        return index

    def settle(self,index,response):
        u=response.usage_metadata
        if u is None or u.prompt_token_count is None or u.total_token_count is None:return
        nin=u.prompt_token_count;nout=max(0,u.total_token_count-nin);actual=price(nin,nout)
        with self.locked() as d:
            r=d['requests'][index]
            if r['status']!='reserved':raise ValueError('A request can be settled only once.')
            # Keep conservative reservations if an unexpected API accounting
            # convention exceeds a documented bound; stop before more requests.
            if actual>Decimal(r['reserved_usd']):raise RuntimeError('Observed usage exceeded reserved bound; reconcile billing before continuing.')
            d['reserved_or_spent_usd']=str(Decimal(d['reserved_or_spent_usd'])-Decimal(r['reserved_usd'])+actual)
            r.update(status='recorded',prompt_tokens=nin,output_including_thinking_tokens=nout,actual_list_price_estimate_usd=str(actual))

    @contextmanager
    def instrument(self):
        from google.genai.models import Models
        original=Models.generate_content
        budget=self
        def generate(client,*args,**kwargs):
            if args:raise ValueError('Only explicit model/config/contents keyword arguments are allowed.')
            if getattr(getattr(client,'_api_client',None),'location',None)!='global':
                raise ValueError('This budget prices only the global Vertex endpoint; no request dispatched.')
            index=budget.reserve(kwargs)
            response=original(client,**kwargs)
            budget.settle(index,response)
            return response
        with patch.object(Models,'generate_content',new=generate):yield self

    def summary(self):
        if not self.path.exists():return {'limit_usd':str(self.limit),'reserved_or_spent_usd':'0','requests':[]}
        return json.loads(self.path.read_text())
