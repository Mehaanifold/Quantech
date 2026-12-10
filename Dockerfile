FROM python:3.12-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
COPY backend backend
COPY requirements.lock .
RUN pip install --no-cache-dir -r requirements.lock
COPY config config
COPY contracts contracts
COPY artifacts artifacts
COPY data/manifest.json data/manifest.json
COPY data/reference_manifest.json data/reference_manifest.json
COPY data/price_repairs.json data/price_repairs.json
CMD ["uvicorn", "quantech.api.main:app", "--app-dir", "backend", "--host", "0.0.0.0", "--port", "8000"]
