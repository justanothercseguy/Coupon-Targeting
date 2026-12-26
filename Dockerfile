# Scoring API image (used by Render, see render.yaml, and by docker run).
# The built-in models are committed in models/registry; accounts, added shops and plans
# go to models/private (never copied in; see .dockerignore), optionally mirrored to
# Supabase Storage when SUPABASE_URL / SUPABASE_SERVICE_KEY are set.
FROM python:3.13-slim

# LightGBM needs the OpenMP runtime.
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements-api.txt .
RUN pip install --no-cache-dir -r requirements-api.txt

COPY uplift/ uplift/
COPY api/ api/
COPY models/ models/

ENV UPLIFT_REGISTRY=/app/models/registry
EXPOSE 8000
# One worker: the model is loaded once per process; scale with more containers.
# Hosts such as Render say which port to listen on in $PORT.
CMD ["sh", "-c", "exec uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
