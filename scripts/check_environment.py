"""Read-only environment checks. Never print credential values."""
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
PACKAGES = [
    'pip', 'streamlit', 'pandas', 'pyarrow', 'numpy', 'requests',
    'python-dotenv', 'pydantic', 'scikit-learn', 'faiss-cpu',
    'sentence-transformers', 'google-genai', 'google-auth', 'langgraph', 'langchain-core',
]


def main():
    packages = {}
    for name in PACKAGES:
        try:
            packages[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            packages[name] = None
    # Parse only simple local config assignments; do not evaluate or display them.
    settings = {}
    config_path = ROOT / '.env'
    if config_path.is_file():
        for raw in config_path.read_text().splitlines():
            line = raw.strip()
            if line and not line.startswith('#') and '=' in line:
                key, value = line.split('=', 1)
                settings[key.strip()] = value.strip().strip('"\'')
    def configured(key):
        return bool(os.environ.get(key) or settings.get(key))
    data = {}
    for key, fallback in [
        ('RECIPE_DATA_PATH', 'data/raw/diet-data-check/recipes.parquet'),
        ('USDA_DATA_PATH', 'data/raw/diet-data-check/usda_sample.zip'),
    ]:
        path = Path(os.environ.get(key) or settings.get(key) or fallback).expanduser()
        if not path.is_absolute():
            path = ROOT / path
        path = path.resolve()
        data[key] = {'path': str(path), 'exists': path.is_file(),
                     'bytes': path.stat().st_size if path.is_file() else None}
    result = {
        'project': str(ROOT),
        'python_version': platform.python_version(),
        'python_executable': sys.executable,
        'isolated_environment': sys.prefix != sys.base_prefix,
        'architecture': platform.machine(),
        'tools': {key: shutil.which(key) for key in ['git', 'docker', 'uv']},
        'packages': packages,
        'configuration_presence_only': {key: configured(key) for key in [
            'LLM_PROVIDER', 'LLM_API_KEY', 'LLM_MODEL', 'LLM_AUTH_METHOD', 'USDA_API_KEY',
            'GOOGLE_CLOUD_PROJECT', 'GOOGLE_CLOUD_LOCATION',
            'OPENAI_API_KEY', 'ANTHROPIC_API_KEY', 'GOOGLE_API_KEY', 'GEMINI_API_KEY',
        ]},
        'local_env_exists': config_path.is_file(),
        'google_adc_file_exists': (Path(os.environ.get('CLOUDSDK_CONFIG', str(Path.home() / '.config/gcloud'))) / 'application_default_credentials.json').is_file(),
        'data': data,
        'free_disk_gib': round(shutil.disk_usage(ROOT).free / 1024**3, 1),
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
