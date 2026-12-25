# Scoring API image. The trained model is not in git (it is a build output),
# so the registry folder is copied in from the build machine if it exists,
# or mounted at run time:  docker run -v $PWD/models/registry:/app/models/registry ...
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
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
