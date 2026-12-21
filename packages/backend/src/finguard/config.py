import os
from functools import lru_cache

from pydantic import BaseModel, field_validator
from sqlalchemy.engine import URL


def _database_url_from_environment() -> str:
    explicit_url = os.getenv("DATABASE_URL")
    if explicit_url:
        return explicit_url

    host = os.getenv("DATABASE_HOST")
    if not host:
        return "postgresql+psycopg://finguard:finguard@localhost:5432/finguard"

    username = os.getenv("DATABASE_USER")
    password = os.getenv("DATABASE_PASSWORD")
    if not username or not password:
        raise ValueError("DATABASE_USER and DATABASE_PASSWORD are required with DATABASE_HOST")

    return URL.create(
        drivername="postgresql+psycopg",
        username=username,
        password=password,
        host=host,
        port=int(os.getenv("DATABASE_PORT", "5432")),
        database=os.getenv("DATABASE_NAME", "finguard"),
    ).render_as_string(hide_password=False)


class Settings(BaseModel):
    app_name: str = "FinGuard"
    app_env: str = "local"
    log_level: str = "INFO"
    cognito_issuer_url: str | None = None
    cognito_client_id: str | None = None
    cognito_user_pool_id: str | None = None
    database_url: str = "postgresql+psycopg://finguard:finguard@localhost:5432/finguard"
    aws_region: str = "ap-south-1"
    s3_bucket: str = "finguard-documents"
    s3_endpoint_url: str | None = None
    s3_presign_endpoint_url: str | None = None
    sqs_endpoint_url: str | None = None
    document_queue_url: str = ""
    document_dlq_url: str = ""
    upload_url_ttl_seconds: int = 600
    max_document_size_bytes: int = 20 * 1024 * 1024
    ocr_provider: str = "mock"
    ocr_space_api_key: str | None = None
    mock_textract_fixture: str = "invoice"
    textract_poll_interval_seconds: float = 2.0
    textract_timeout_seconds: float = 180.0
    embedding_provider: str = "mock"
    embedding_model: str = "text-embedding-3-small"
    embedding_dimensions: int = 1536
    openai_api_key: str | None = None
    llm_provider: str = "mock"
    llm_model: str = "gpt-4o-mini"

    @field_validator("ocr_provider")
    @classmethod
    def validate_ocr_provider(cls, value: str) -> str:
        if value not in {"mock", "textract", "ocr_space"}:
            raise ValueError("OCR_PROVIDER must be 'mock', 'textract', or 'ocr_space'")
        return value

    @field_validator("embedding_provider")
    @classmethod
    def validate_embedding_provider(cls, value: str) -> str:
        if value not in {"mock", "openai"}:
            raise ValueError("EMBEDDING_PROVIDER must be mock or openai")
        return value

    @field_validator("llm_provider")
    @classmethod
    def validate_llm_provider(cls, value: str) -> str:
        if value not in {"mock", "openai"}:
            raise ValueError("LLM_PROVIDER must be mock or openai")
        return value

    @field_validator("embedding_dimensions")
    @classmethod
    def validate_embedding_dimensions(cls, value: int) -> int:
        if value != 1536:
            raise ValueError("This migration currently supports 1536-dimensional embeddings")
        return value

    @field_validator("textract_poll_interval_seconds", "textract_timeout_seconds")
    @classmethod
    def validate_textract_timeouts(cls, value: float) -> float:
        if value <= 0:
            raise ValueError("Textract polling and timeout settings must be positive")
        return value

    @classmethod
    def from_environment(cls) -> "Settings":
        return cls(
            app_name=os.getenv("APP_NAME", "FinGuard"),
            app_env=os.getenv("APP_ENV", "local"),
            log_level=os.getenv("LOG_LEVEL", "INFO"),
            cognito_issuer_url=os.getenv("COGNITO_ISSUER_URL") or None,
            cognito_client_id=os.getenv("COGNITO_CLIENT_ID") or None,
            cognito_user_pool_id=os.getenv("COGNITO_USER_POOL_ID") or None,
            database_url=_database_url_from_environment(),
            aws_region=os.getenv("AWS_DEFAULT_REGION", "ap-south-1"),
            s3_bucket=os.getenv("S3_BUCKET", "finguard-documents"),
            s3_endpoint_url=os.getenv("S3_ENDPOINT_URL") or None,
            s3_presign_endpoint_url=os.getenv("S3_PRESIGN_ENDPOINT_URL") or None,
            sqs_endpoint_url=os.getenv("SQS_ENDPOINT_URL") or None,
            document_queue_url=os.getenv("DOCUMENT_QUEUE_URL", ""),
            document_dlq_url=os.getenv("DOCUMENT_DLQ_URL", ""),
            upload_url_ttl_seconds=int(os.getenv("UPLOAD_URL_TTL_SECONDS", "600")),
            max_document_size_bytes=int(
                os.getenv("MAX_DOCUMENT_SIZE_BYTES", str(20 * 1024 * 1024))
            ),
            ocr_provider=os.getenv("OCR_PROVIDER", "mock").lower(),
            ocr_space_api_key=os.getenv("OCR_SPACE_API_KEY") or None,
            mock_textract_fixture=os.getenv("MOCK_TEXTRACT_FIXTURE", "invoice"),
            textract_poll_interval_seconds=float(os.getenv("TEXTRACT_POLL_INTERVAL_SECONDS", "2")),
            textract_timeout_seconds=float(os.getenv("TEXTRACT_TIMEOUT_SECONDS", "180")),
            embedding_provider=os.getenv("EMBEDDING_PROVIDER", "mock").lower(),
            embedding_model=os.getenv("EMBEDDING_MODEL", "text-embedding-3-small"),
            embedding_dimensions=int(os.getenv("EMBEDDING_DIMENSIONS", "1536")),
            openai_api_key=os.getenv("OPENAI_API_KEY") or None,
            llm_provider=os.getenv("LLM_PROVIDER", "mock").lower(),
            llm_model=os.getenv("LLM_MODEL", "gpt-4o-mini"),
        )


@lru_cache
def get_settings() -> Settings:
    return Settings.from_environment()
