FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY api ./api
COPY ingest ./ingest
# Shell form so $PORT (injected by Render/Railway/etc.) expands; default 8000.
CMD uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8000}
