# FinGuard

FinGuard is a local-first accounts payable compliance and reconciliation copilot for Indian SMEs. See [the architecture](docs/ARCHITECTURE.md) and [the project status](docs/PROJECT_STATUS.md).

## Start locally

1. Copy `.env.example` to `.env` if you need to override the local defaults.
2. Start dependencies and the web/API foundation with Docker Compose:

   ```sh
   docker compose up --build
   ```

3. Check the API at <http://localhost:8000/health>, readiness at <http://localhost:8000/ready>, and the web app at <http://localhost:3000>.
4. Apply database migrations from the backend container:

   ```sh
   docker compose exec api alembic upgrade head
   ```

LocalStack exposes S3/SQS-compatible APIs at <http://localhost:4566>. The application does not create cloud resources. Stop the local stack with `docker compose down`; add `-v` only when you intend to remove local database data.

## Case management API

Create a local tenant record before using tenant-scoped case/vendor routes:

```sh
docker compose exec db psql -U finguard -d finguard -c "INSERT INTO tenants (id, name, slug) VALUES ('00000000-0000-4000-8000-000000000001', 'Demo Company', 'demo') ON CONFLICT (slug) DO NOTHING"
```

Create a vendor and case using the returned tenant ID:

```sh
curl -X POST http://localhost:8000/api/v1/tenants/00000000-0000-4000-8000-000000000001/vendors \
  -H 'Content-Type: application/json' \
  -d '{"name":"Example Supplier","gstin":"27ABCDE1234F1Z5"}'
curl -X POST http://localhost:8000/api/v1/tenants/00000000-0000-4000-8000-000000000001/cases \
  -H 'Content-Type: application/json' \
  -d '{"vendor_id":"<vendor-id-from-first-response>"}'
```

Case/vendor routes are not authenticated until Milestone 4; use them only in the local development environment.

## Backend checks

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
ruff check .
mypy packages/backend/src
pytest
```

This milestone establishes the foundation only. Business models, API features, queue processing, and frontend workflows are added in later milestones.
