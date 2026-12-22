from collections.abc import Callable
from functools import lru_cache
from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from finguard.config import Settings, get_settings
from finguard.database import get_session
from finguard.models import Membership, User

bearer_scheme = HTTPBearer(auto_error=False)


def unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or missing credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


@lru_cache(maxsize=8)
def _jwks_client(issuer: str) -> PyJWKClient:
    return PyJWKClient(f"{issuer}/.well-known/jwks.json", timeout=5)


def decode_cognito_subject(token: str, settings: Settings) -> str:
    issuer = settings.cognito_issuer_url
    client_id = settings.cognito_client_id
    if not issuer or not client_id:
        raise unauthorized()

    try:
        key = _jwks_client(issuer).get_signing_key_from_jwt(token).key
        claims = jwt.decode(
            token,
            key,
            algorithms=["RS256"],
            issuer=issuer,
            options={"verify_aud": False},
        )
    except (jwt.PyJWTError, OSError, ValueError) as exc:
        raise unauthorized() from exc

    if claims.get("token_use") != "access" or claims.get("client_id") != client_id:
        raise unauthorized()
    subject = claims.get("sub")
    if not isinstance(subject, str) or not subject:
        raise unauthorized()
    return subject


def cognito_user_profile(access_token: str) -> tuple[str, str, str | None]:
    """Resolve the verified Cognito principal profile from its access token."""
    import boto3  # type: ignore[import-untyped]

    try:
        response = boto3.client("cognito-idp").get_user(AccessToken=access_token)
    except Exception as exc:
        raise unauthorized() from exc
    attributes = {item["Name"]: item["Value"] for item in response.get("UserAttributes", [])}
    subject = attributes.get("sub")
    email = attributes.get("email")
    username = response.get("Username")
    if not subject or not email or not username:
        raise unauthorized()
    return subject, email, attributes.get("name")


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> User:
    if credentials is None:
        raise unauthorized()

    token = credentials.credentials
    if token.startswith("local:"):
        if settings.app_env != "local":
            raise unauthorized()
        try:
            user_id = UUID(token.removeprefix("local:"))
        except ValueError as exc:
            raise unauthorized() from exc
        user = db.scalar(select(User).where(User.id == user_id))
    else:
        subject = decode_cognito_subject(token, settings)
        user = db.scalar(select(User).where(User.identity_subject == subject))
        if user is None:
            _, email, display_name = cognito_user_profile(token)
            user = User(identity_subject=subject, email=email, display_name=display_name)
            db.add(user)
            try:
                db.commit()
            except Exception:
                db.rollback()
                user = db.scalar(select(User).where(User.identity_subject == subject))

    if user is None:
        raise unauthorized()
    return user


def require_tenant_roles(*allowed_roles: str) -> Callable[..., Membership]:
    def dependency(
        tenant_id: UUID,
        user: Annotated[User, Depends(get_current_user)],
        db: Annotated[Session, Depends(get_session)],
    ) -> Membership:
        membership = db.scalar(
            select(Membership).where(
                Membership.tenant_id == tenant_id,
                Membership.user_id == user.id,
            )
        )
        if membership is None or membership.role not in allowed_roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")
        return membership

    return dependency
