FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
COPY backend backend
COPY requirements.lock .
RUN pip install --no-cache-dir -r requirements.lock
COPY config config
COPY contracts contracts
COPY artifacts artifacts
COPY scripts scripts
COPY data/manifest.json data/manifest.json
COPY data/reference_manifest.json data/reference_manifest.json
COPY data/price_repairs.json data/price_repairs.json
RUN useradd --uid 10001 --create-home quantech
USER 10001
ENV PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MPLCONFIGDIR=/tmp/matplotlib
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/ready', timeout=8)"
CMD ["uvicorn", "quantech.api.main:app", "--app-dir", "backend", "--host", "0.0.0.0", "--port", "8000"]
