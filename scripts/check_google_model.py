"""Make one small Gemini request using local Google Cloud ADC credentials."""
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    try:
        from dotenv import load_dotenv
        import google.auth
        from google.auth.exceptions import DefaultCredentialsError
        from google import genai
        from google.genai import errors, types
    except ImportError:
        print('Missing dependencies. Run: python -m pip install google-genai==3.4.0 python-dotenv')
        return 1

    load_dotenv(ROOT / '.env', override=False)
    project = os.getenv('GOOGLE_CLOUD_PROJECT', '').strip()
    location = os.getenv('GOOGLE_CLOUD_LOCATION', 'global').strip()
    model = os.getenv('LLM_MODEL', 'gemini-3.8-flash').strip()
    if not project:
        print('Set GOOGLE_CLOUD_PROJECT in your local .env first.')
        return 1
    try:
        credentials, _ = google.auth.default(
            scopes=['https://www.googleapis.com/auth/cloud-platform']
        )
    except DefaultCredentialsError:
        print('Google login is required. Run: gcloud auth application-default login')
        return 1

    try:
        with genai.Client(
            vertexai=True,
            project=project,
            location=location,
            credentials=credentials,
            http_options=types.HttpOptions(
                api_version='v1', timeout=30000,
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        ) as client:
            response = client.models.generate_content(
                model=model,
                contents='Reply with exactly: OK',
                config=types.GenerateContentConfig(
                    temperature=0, max_output_tokens=64,
                ),
            )
        usage = response.usage_metadata
        text = response.text or ''
        result = {
            'request_succeeded': True,
            'project': project,
            'location': location,
            'model': model,
            'response': text,
            'total_tokens': usage.total_token_count if usage else None,
        }
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if not text.strip():
            print('The request succeeded but produced no visible text within the token limit.')
            return 2
        return 0
    except errors.APIError as exc:
        # Do not display request headers, credentials or token values.
        print(json.dumps({'request_succeeded': False, 'code': exc.code,
                          'status': exc.status}, ensure_ascii=False))
        return 1
    except Exception as exc:
        print('Connection failed: ' + type(exc).__name__)
        return 1


if __name__ == '__main__':
    sys.exit(main())
