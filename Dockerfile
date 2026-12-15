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
RUN useradd -m -u 10001 sira && mkdir /app/.sira && chown sira /app/.sira
COPY api/ api/
USER sira

FROM base AS worker
USER root
COPY modulos/imagen/requirements.txt imagen.txt
RUN pip install --no-cache-dir -r imagen.txt tokenizers==0.23.3
COPY modulos/ modulos/
USER sira
CMD ["python","-m","api.worker"]

FROM base AS api
COPY --from=web /web/dist web/dist/
CMD ["python","-m","uvicorn","api.main:app","--host","0.0.0.0","--port","8000"]
