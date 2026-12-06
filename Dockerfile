# syntax=docker/dockerfile:1
# Linux amd64 deployment; the Python base index digest was resolved during M5 preparation.
FROM python:3.12.4-slim-bookworm@sha256:a3e58f9399353be051735f09be0316bfdeab571a5c6a24fd78b92df85bcb2d85 AS base
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 LLM_PROVIDER=ollama HOME=/tmp/mealplan
RUN groupadd --gid 10001 mealplan && useradd --uid 10001 --gid 10001 --no-create-home mealplan
WORKDIR /app

FROM base AS model
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl zstd libgomp1 \
    && rm -rf /var/lib/apt/lists/*
COPY deploy/gcp-target.json /tmp/gcp-target.json
RUN python - <<'PY'
import hashlib,json,subprocess,urllib.request
from pathlib import Path
c=json.loads(Path('/tmp/gcp-target.json').read_text());p=Path('/tmp/ollama.tar.zst')
with urllib.request.urlopen(c['ollama_url'],timeout=90) as source,p.open('wb') as target:
    while chunk:=source.read(1024*1024):target.write(chunk)
with p.open('rb') as source: sha=hashlib.file_digest(source,'sha256').hexdigest()
assert sha==c['ollama_sha256'] and p.stat().st_size==c['ollama_bytes'],'Ollama integrity failure'
Path('/opt/ollama').mkdir()
subprocess.run(['tar','-xf',str(p),'-C','/opt/ollama'],check=True)
p.unlink()
PY
ENV OLLAMA_HOST=127.0.0.1:11435 OLLAMA_MODELS=/models OLLAMA_NO_CLOUD=1 \
    OLLAMA_NUM_PARALLEL=1 OLLAMA_MAX_LOADED_MODELS=1 OLLAMA_CONTEXT_LENGTH=8192 \
    OLLAMA_FLASH_ATTENTION=1 OLLAMA_KV_CACHE_TYPE=q8_0 OLLAMA_KEEP_ALIVE=2m OLLAMA_NOHISTORY=1 \
    NVIDIA_VISIBLE_DEVICES=all NVIDIA_DRIVER_CAPABILITIES=compute,utility
USER 10001:10001
CMD ["/opt/ollama/bin/ollama", "serve"]

FROM base AS app
COPY requirements-langgraph-lock.txt ./
RUN python -m pip install --no-cache-dir -r requirements-langgraph-lock.txt
COPY app.py ./
COPY src/ src/
COPY scripts/ scripts/
COPY config/ config/
COPY deploy/ deploy/
COPY static/ static/
COPY .streamlit/config.toml .streamlit/config.toml
USER 10001:10001
ENTRYPOINT ["python", "deploy/container_entry.py"]
CMD ["python", "-m", "streamlit", "run", "app.py", "--server.address=127.0.0.1", "--server.port=8501", "--server.headless=true"]
