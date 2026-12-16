FROM node:22-bookworm-slim AS web
WORKDIR /web
COPY web/package*.json ./
RUN npm ci --no-fund --no-audit
COPY web/ .
RUN npm run build

FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY api/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY modulos/imagen/requirements.txt imagen.txt
RUN pip install --no-cache-dir -r imagen.txt tokenizers==0.23.3
RUN useradd -m -u 10001 sira && mkdir /app/.sira && chown sira /app/.sira

FROM base AS modelos
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu --no-deps torch==2.11.0+cpu
COPY modulos/audio/requirements-inferencia.txt audio.txt
RUN pip install --no-cache-dir -r audio.txt && pip check
ENV HF_HUB_OFFLINE=1 OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false

FROM modelos AS worker
COPY api/ api/

COPY modulos/ modulos/
USER sira
CMD ["python","-m","api.worker"]

FROM base AS api
COPY api/ api/
COPY modulos/audio/src/contrato_audio.py modulos/audio/src/contrato_audio.py
COPY modulos/texto/inferencia.py modulos/texto/inferencia.py
COPY --from=web /web/dist web/dist/
USER sira
CMD ["python","-m","uvicorn","api.main:app","--host","0.0.0.0","--port","8000"]
