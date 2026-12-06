"""Verify the pinned self-hosted endpoint; inference is opt-in with --generate."""
import argparse,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from meal_agent.model_provider import runtime_config
from meal_agent.local_llm import LocalOllama,LocalModelError


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--generate',action='store_true');args=parser.parse_args()
    try:
        client=LocalOllama(runtime_config(ROOT));verified=client.preflight()
        result={'ready':True,'provider':'ollama','model':client.model,'runtime_version':verified['version'],
                'digest':verified['installed']['digest'],'cloud_fallback':False,'paid_api_calls':0}
        if args.generate:
            value,usage=client.chat([{'role':'user','content':'Return ready=true in the requested JSON object.'}],{
                'type':'object','properties':{'ready':{'type':'boolean'}},'required':['ready'],'additionalProperties':False})
            if value!={'ready':True}:raise ValueError('Unexpected local generation result')
            result['generation']=value;result['usage']=usage
        print(json.dumps(result,indent=2));return 0
    except (LocalModelError,ValueError,OSError,KeyError):
        print('Local model not ready. Start python scripts/serve_local_model.py; if assets are missing, run the pinned setup. No cloud fallback was attempted.')
        return 2


if __name__=='__main__':raise SystemExit(main())
