# Deploying the frozen research demo

The release ships an offline API and a production React build served by Nginx. Docker Compose publishes only `http://127.0.0.1:8080`; `/api/` proxies to the internal API. No hosting account, paid resource, public domain or live trading connection is provisioned.

## Start and verify

Install Docker with Compose v2, then from the repository root:

```sh
docker compose config --quiet
docker compose up --build --wait --wait-timeout 300
curl --fail http://127.0.0.1:8080/api/ready
python scripts/verify_release.py --base-url http://127.0.0.1:8080/api --output artifacts/release/deployment_verification.json
```

The verification command requires the Python environment from the quickstart. The containers themselves require no local Python or Node. First-time image builds download base images and locked dependencies. Once built, analytical serving uses committed artifacts and needs no external market API or API key. Optional browser fonts may fall back to system fonts without connectivity.

`GET /health` checks the API process. `GET /ready` verifies the frozen textual artifact/source manifest and returns 503 for missing or altered files. Readiness does not mean that the source is current or that the model is approved. Live governance uses the server's date in Asia/Kolkata; the December 2026 snapshot will correctly acquire freshness warnings over time.

The API runs as UID 10001; Nginx runs as its unprivileged nginx user on port 8080. Both use read-only root filesystems, writable temporary storage, dropped capabilities and no privilege escalation. API numerical thread counts are bounded. Nginx bounds request bodies at 256 KiB. The API is stateless; entered portfolios are not persisted by the service. Container logs can contain request paths, so avoid putting holdings into URLs.

## Operations and rollback

```sh
docker compose ps
docker compose logs --tail 100 api web
docker compose down
```

Record the deployed git commit and image IDs using `git rev-parse HEAD` and `docker compose images`. To roll back, check out a previously verified commit in a separate checkout, build its images and run its smoke checks before switching traffic. Keep the previous images until the new release passes. Refreshing evidence is a reviewed research change: regenerate the relevant reports, contracts and release manifest together, then rerun checks. Never regenerate the manifest merely to silence an unexplained mismatch.

Base images are digest-pinned in the Dockerfiles. Python packages use `requirements.lock`; frontend dependencies use `frontend/package-lock.json`. Revisit base image digests deliberately for security updates and record the new image IDs. Dependency installation still requires reachable package registries; the dependency locks are not a vendored package mirror.

## Public hosting boundary

This configuration is a local/private research deployment. Before exposing it publicly, configure TLS, authentication, rate limits, request/concurrency budgets, log retention and monitoring at an authenticated gateway. No public-host security certification or production model approval is implied. There is no brokerage execution, investor suitability process or production SLA. Increase CPU/memory only after measuring the simulation and optimization workload; the 120-second proxy timeout is not a performance promise.

CI builds the production images, waits for integrity readiness, exercises the APIs through Nginx and runs the dashboard browser suite against the production build. Inspect the specific commit's Actions result before deploying. A developer machine without Docker cannot establish container behavior locally.

Configuration follows the documented [Compose health dependency](https://docs.docker.com/compose/how-tos/startup-order/) and [service settings](https://docs.docker.com/reference/compose-file/services/). The Nginx runtime is based on the [official image](https://hub.docker.com/_/nginx/).
