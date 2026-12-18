import os
from functools import lru_cache

from pydantic import BaseModel, field_validator


class Settings(BaseModel):
    app_name: str = "FinGuard"
    app_env: str = "local"
    log_level: str = "INFO"
    cognito_issuer_url: str | None = None
    cognito_client_id: str | None = None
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
    mock_textract_fixture: str = "invoice"
    textract_poll_interval_seconds: float = 2.0
    textract_timeout_seconds: float = 180.0

    @field_validator("ocr_provider")
    @classmethod
    def validate_ocr_provider(cls, value: str) -> str:
        if value not in {"mock", "textract"}:
            raise ValueError("OCR_PROVIDER must be 'mock' or 'textract'")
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
            database_url=os.getenv(
                "DATABASE_URL", "postgresql+psycopg://finguard:finguard@localhost:5432/finguard"
            ),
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
            mock_textract_fixture=os.getenv("MOCK_TEXTRACT_FIXTURE", "invoice"),
            textract_poll_interval_seconds=float(os.getenv("TEXTRACT_POLL_INTERVAL_SECONDS", "2")),
            textract_timeout_seconds=float(os.getenv("TEXTRACT_TIMEOUT_SECONDS", "180")),
        )


@lru_cache
def get_settings() -> Settings:
    return Settings.from_environment()
