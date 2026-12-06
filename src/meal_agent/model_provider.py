"""One explicit runtime provider. Historical cloud adapters are never a fallback."""
import json
import os
from pathlib import Path


def runtime_config(root):
    from dotenv import load_dotenv
    root=Path(root)
    load_dotenv(root/'.env',override=False)
    provider=os.getenv('LLM_PROVIDER','ollama').strip().lower()
    if provider!='ollama':
        raise ValueError('This runtime requires LLM_PROVIDER=ollama. Cloud fallback is disabled.')
    # Config is code-owned, never supplied by a conversation or saved plan.
    source=Path(__file__).resolve().parents[2]
    profile=json.loads((source/'config/local-runtime.json').read_text())
    config=json.loads((source/profile['base_config']).read_text())
    selected=os.getenv('LLM_MODEL','').strip()
    if selected and selected not in {config['served_model'],config['served_model']+':latest'}:
        raise ValueError('LLM_MODEL must match the pinned self-hosted alias; remote model selection is disabled.')
    config.update({k:profile[k] for k in ['num_ctx','num_predict','request_timeout_seconds']})
    config['production_app_migrated']=profile.get('production_app_migrated',False)
    if profile['cloud_fallback'] is not False:raise ValueError('Cloud fallback is forbidden.')
    if os.getenv('MEALPLAN_LOCAL_BASE_URL'):config['base_url']=os.environ['MEALPLAN_LOCAL_BASE_URL']
    return config


def intent_parser(root):
    from .local_parsers import LocalIntentParser
    return LocalIntentParser(root,runtime_config(root))


def prep_parser(root):
    from .local_parsers import LocalPrepParser
    return LocalPrepParser(root,runtime_config(root))
