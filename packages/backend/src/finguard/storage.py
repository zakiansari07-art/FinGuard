"""Private S3-compatible document storage."""

from functools import lru_cache
from typing import Any, cast

import boto3  # type: ignore[import-untyped]
from botocore.config import Config  # type: ignore[import-untyped]

from finguard.config import get_settings


@lru_cache(maxsize=1)
def _s3_client() -> Any:
    settings = get_settings()
    endpoint_url = settings.s3_endpoint_url
    return boto3.client(
        "s3",
        region_name=settings.aws_region,
        endpoint_url=endpoint_url,
        config=Config(s3={"addressing_style": "path"}) if endpoint_url else None,
    )


@lru_cache(maxsize=1)
def _presign_client() -> Any:
    settings = get_settings()
    endpoint_url = settings.s3_presign_endpoint_url or settings.s3_endpoint_url
    if endpoint_url is None:
        endpoint_url = f"https://s3.{settings.aws_region}.amazonaws.com"
    return boto3.client(
        "s3",
        region_name=settings.aws_region,
        endpoint_url=endpoint_url,
        config=Config(s3={"addressing_style": "path"}) if endpoint_url else None,
    )


def create_upload_url(object_key: str, media_type: str) -> str:
    settings = get_settings()
    return cast(
        str,
        _presign_client().generate_presigned_url(
            "put_object",
            Params={"Bucket": settings.s3_bucket, "Key": object_key, "ContentType": media_type},
            ExpiresIn=settings.upload_url_ttl_seconds,
        ),
    )


def create_download_url(object_key: str) -> str:
    settings = get_settings()
    return cast(
        str,
        _presign_client().generate_presigned_url(
            "get_object",
            Params={"Bucket": settings.s3_bucket, "Key": object_key},
            ExpiresIn=settings.upload_url_ttl_seconds,
        ),
    )


def head_document(object_key: str) -> dict[str, Any]:
    return cast(
        dict[str, Any], _s3_client().head_object(Bucket=get_settings().s3_bucket, Key=object_key)
    )


def read_signature(object_key: str, length: int = 8) -> bytes:
    response = _s3_client().get_object(
        Bucket=get_settings().s3_bucket, Key=object_key, Range=f"bytes=0-{length - 1}"
    )
    body = response["Body"]
    try:
        return cast(bytes, body.read(length))
    finally:
        body.close()


def read_document_bytes(object_key: str) -> bytes:
    response = _s3_client().get_object(Bucket=get_settings().s3_bucket, Key=object_key)
    body = response["Body"]
    try:
        return cast(bytes, body.read())
    finally:
        body.close()


def delete_document(object_key: str) -> None:
    _s3_client().delete_object(Bucket=get_settings().s3_bucket, Key=object_key)


def store_private_bytes(object_key: str, content: bytes, media_type: str) -> None:
    _s3_client().put_object(
        Bucket=get_settings().s3_bucket,
        Key=object_key,
        Body=content,
        ContentType=media_type,
    )
