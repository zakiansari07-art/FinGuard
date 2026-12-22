FROM python:3.12-slim

WORKDIR /app

COPY pyproject.toml ./
COPY alembic.ini ./
COPY packages/backend/src ./packages/backend/src
COPY packages/backend/migrations ./packages/backend/migrations
COPY services/api ./services/api

RUN pip install --no-cache-dir .


EXPOSE 8000

CMD ["uvicorn", "services.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
