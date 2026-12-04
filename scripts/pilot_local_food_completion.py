"""Pinned local-model proposals for labeled food/weight estimates; no cloud API.

This pilot never promotes its output to qualified recipes.
"""
import argparse,hashlib,json,sys,time
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
PROMPT='''You normalize recipe ingredients for a research meal planner. Source recipe text must remain unchanged. You may propose a clearly labeled nutrition-reference proxy and estimated household weight. This is an estimate, not an author fact.
Choose fdc_id ONLY from the supplied candidates. Use a close culinary nutrition proxy if an exact named variety/brand is absent, explicitly describing the difference. Never substitute animal species, raw for explicitly cooked food, flour for cooked grain, or solid for a liquid ingredient. If no sensible reference exists, return unresolved.
Return ONLY one JSON object: {"case_id": integer, "status":"project_estimate" or "unresolved", "fdc_id":integer or null, "unit":string or null, "grams_per_unit_estimate":number or null, "edible_fraction_estimate":number or null, "assumptions":[strings], "reason":string}.
For volume use unit="cup" (240 ml) and estimated edible grams in that cup. Prefer source portions; when preparation differs, explicitly describe the density approximation.
For count use the source count unit, or "item" for an identifiable whole food. Estimate ONE edible item/container, describe assumed size. An unspecified number before an uncountable ingredient is unresolved; do not invent its missing unit.
For mass or package_mass use unit="gram", grams_per_unit_estimate=1, and edible_fraction_estimate=1 unless bones/peels/draining genuinely require an explicitly estimated yield. Do not invent nutrient numbers. Any estimated yield must be stated as an assumption.
For other kinds return unresolved. Set unavailable values to null. Be conservative with incompatible forms, but ordinary named-variety/brand differences may be labeled nutrition proxies.'''

def run(limit,semantic=False):
    if limit<1 or limit>64:raise ValueError('Pilot limited to 1–64 distinct food keys')
    job=ROOT/'data/processed/m5-data/100k-annotation-job-20261203T045416421997Z';data=json.loads((job/'job-input.json').read_text());catalog={f['fdc_id']:f for f in data['catalog']}
    report=json.loads((ROOT/'data/processed/m5-data/cached-transfer-20261203T175919106589Z/report.json').read_text());wanted=[x[0] for x in report['top_remaining_gaps']]
    def identity(s):return ' '.join(sorted(x for x in __import__('re').findall('[a-z0-9]+',s.casefold()) if x not in {'finely','coarsely','fresh','freshly','divided'}))
    chosen=[]
    for food in wanted:
        candidates=[c for c in data['cases'] if c['mapping_key']==identity(food) and c['kind'] in {'volume','mass','package_mass','count','count_or_unit_unspecified'}]
        if candidates:chosen.append(max(candidates,key=lambda c:c['affected_lines']))
        if len(chosen)==limit:break
    semantic_cases={}
    if semantic:
        folder=ROOT/json.loads((ROOT/'data/processed/m5-data/latest-semantic-food-candidates.json').read_text())['path']
        semantic_cases={r['case']['mapping_key']:r for r in json.loads((folder/'cases.json').read_text())}
    effective_prompt=PROMPT+'\nKeep assumptions under 30 words total and reason under 15 words. Whipped dessert toppings are not mayonnaise/salad dressings. Breakfast rice cereals are not rice-marshmallow candy bars. Follow declared raw/cooked query defaults when the source leaves that attribute unspecified.'
    out=ROOT/'data/processed/m5-data'/datetime.now(timezone.utc).strftime('local-food-pilot-%Y%m%dT%H%M%S%fZ');out.mkdir();(out/'prompt.txt').write_text(effective_prompt)
    modeldir=ROOT/'data/models/qwen3-4b-instruct-2507-4bit';provenance=json.loads((modeldir/'download-provenance.json').read_text());(out/'model-provenance.json').write_text(json.dumps(provenance,indent=2)+'\n')
    from mlx_lm import load,generate
    from mlx_lm.sample_utils import make_sampler
    model,tokenizer=load(str(modeldir));results=[]
    for case in chosen:
        if semantic:
            entry=semantic_cases[case['mapping_key']];case=dict(case,candidate_ids=[r['fdc_id'] for r in entry['candidates']]);inp={'case':case,'project_query_hint_not_author_fact':entry['query'],'candidates':entry['candidates']}
        else:inp={'case':case,'candidates':[catalog[x] for x in case['candidate_ids']]}
        text=effective_prompt+'\n'+json.dumps(inp,ensure_ascii=False)
        prompt=tokenizer.apply_chat_template([{'role':'user','content':text}],tokenize=False,add_generation_prompt=True)
        start=time.time();raw=generate(model,tokenizer,prompt=prompt,max_tokens=320,sampler=make_sampler(temp=0),verbose=False)
        record=dict(case_id=case['case_id'],mapping_key=case['mapping_key'],input=inp,response_text=raw,elapsed_seconds=round(time.time()-start,3),recipe_qualification_granted=False,semantic_approval='pending')
        try:
            cleaned=raw.strip();cleaned=cleaned.removeprefix('```json').removeprefix('```').removesuffix('```').strip();parsed=json.loads(cleaned)
            assert parsed['case_id']==case['case_id'] and parsed['status'] in ['project_estimate','unresolved']
            assert parsed['fdc_id'] in case['candidate_ids'] if parsed['status']=='project_estimate' else parsed['fdc_id'] is None
            if isinstance(parsed.get('assumptions'),str):parsed['assumptions']=[parsed['assumptions']];record['format_normalization']='single_assumption_string_to_list'
            assert isinstance(parsed['assumptions'],list)
            if parsed['status']=='project_estimate':
                assert parsed['assumptions'] and 0<float(parsed['grams_per_unit_estimate'])<=10000 and 0<float(parsed['edible_fraction_estimate'])<=1
                if case['kind'] in ['mass','package_mass']:
                    record['mass_field_policy']='Only chosen profile and edible-yield proposal used; original source mass remains authoritative.'
                    parsed['unit']='gram';parsed['grams_per_unit_estimate']=1
                if case['kind']=='volume':assert parsed['unit']=='cup'
                if case['kind'] in ['mass','package_mass']:assert parsed['unit']=='gram' and float(parsed['grams_per_unit_estimate'])==1
                if case['kind'] in ['count','count_or_unit_unspecified']:assert parsed['unit']==(case['unit'] or 'item')
            record.update(parsed=parsed,structural_validation='passed')
        except Exception as e:record.update(structural_validation='rejected',error_type=type(e).__name__)
        (out/f"case-{case['case_id']:05d}.json").write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n');results.append(record)
        (out/'report.json').write_text(json.dumps(dict(completed=len(results),requested=len(chosen),local_inference=True,paid_api_calls=0,newly_qualified_recipes=0,model=provenance,script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),cases=[{'case_id':r['case_id'],'food':r['mapping_key'],'validation':r['structural_validation']} for r in results]),indent=2)+'\n')
        print(json.dumps(dict(food=case['mapping_key'],validation=record['structural_validation'],seconds=record['elapsed_seconds'],output=str(out))),flush=True)
    return out
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--limit',type=int,default=8);p.add_argument('--semantic',action='store_true');a=p.parse_args();run(a.limit,a.semantic)
