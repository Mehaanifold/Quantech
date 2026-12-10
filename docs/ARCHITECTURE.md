# Architecture

The React client calls the FastAPI service through the development proxy. Pydantic response models define OpenAPI. Generated TypeScript declarations and checked JSON fixtures connect the two applications.

```mermaid
flowchart LR
  Provider[Yahoo / provenance CSV] --> Refresh[Explicit audit and refresh]
  Refresh --> Cache[Local parquet snapshots]
  Refresh --> Manifest[Manifest and audit evidence]
  Cache --> Research[Upcoming research engines]
  Manifest --> API[FastAPI]
  Research --> API
  API --> Web[React dashboard]
```

Price reads never trigger a refresh. The manifest identifies source, conventions, date coverage and content hashes. The audit can finish with unavailable instruments and an unready universe. The next stage reviews that evidence before selecting the training universe.

Development endpoints currently expose health and the saved audit. Portfolio calculations become API routes once their point-in-time adapters and contracts are ready. The canonical portfolio schema records weights, date, snapshot ID and optional capital value.

Fixed random seeds are passed explicitly into research generators. Simple returns preserve missing observations. The preliminary observed-session calendar is replaced or checked against an official exchange calendar before training.

Docker Compose shares the API network namespace so Vite can use the same local upstream in both execution modes. Both ports are published on the API service.
