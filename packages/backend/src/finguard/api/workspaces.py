from typing import Annotated
from uuid import UUID

import boto3  # type: ignore[import-untyped]
from botocore.exceptions import ClientError  # type: ignore[import-untyped]
from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from finguard.auth import get_current_user, require_tenant_roles
from finguard.config import Settings, get_settings
from finguard.database import get_session
from finguard.models import Membership, MembershipAuditEvent, Tenant, User
from finguard.schemas.case_management import (
    MemberInvite,
    MemberRead,
    MemberRoleUpdate,
    WorkspaceCreate,
)

router = APIRouter(prefix="/api/v1", tags=["workspace-administration"])
bearer = HTTPBearer(auto_error=False)


@router.get("/workspaces")
def list_my_workspaces(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_session)],
) -> list[dict[str, object]]:
    rows = db.execute(
        select(Tenant.id, Tenant.name, Tenant.slug, Membership.role)
        .join(Membership, Membership.tenant_id == Tenant.id)
        .where(Membership.user_id == user.id)
        .order_by(Tenant.name)
    ).all()
    return [{"id": row.id, "name": row.name, "slug": row.slug, "role": row.role} for row in rows]


@router.post("/workspaces", status_code=status.HTTP_201_CREATED)
def create_workspace(
    payload: WorkspaceCreate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_session)],
) -> dict[str, object]:
    tenant = Tenant(name=payload.name, slug=payload.slug)
    db.add(tenant)
    db.flush()
    db.add(Membership(tenant_id=tenant.id, user_id=user.id, role="admin"))
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Workspace slug is already in use") from exc
    db.refresh(tenant)
    return {"id": tenant.id, "name": tenant.name, "slug": tenant.slug, "role": "admin"}


@router.get("/tenants/{tenant_id}/members", response_model=list[MemberRead])
def list_members(
    tenant_id: UUID,
    _: Annotated[Membership, Depends(require_tenant_roles("admin"))],
    db: Annotated[Session, Depends(get_session)],
) -> list[MemberRead]:
    rows = db.execute(
        select(User.id, User.email, User.display_name, Membership.role)
        .join(Membership, Membership.user_id == User.id)
        .where(Membership.tenant_id == tenant_id)
        .order_by(User.email)
    ).all()
    return [
        MemberRead(user_id=row.id, email=row.email, display_name=row.display_name, role=row.role)
        for row in rows
    ]


@router.get("/tenants/{tenant_id}/membership")
def get_my_membership(
    membership: Annotated[
        Membership,
        Depends(require_tenant_roles("admin", "member", "approver")),
    ],
) -> dict[str, str]:
    return {"role": membership.role}


@router.post("/tenants/{tenant_id}/members/invitations", response_model=MemberRead, status_code=201)
def invite_member(
    tenant_id: UUID,
    payload: MemberInvite,
    actor: Annotated[Membership, Depends(require_tenant_roles("admin"))],
    db: Annotated[Session, Depends(get_session)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MemberRead:
    email = payload.email.lower()
    user = db.scalar(select(User).where(func.lower(User.email) == email))
    if user is not None and db.get(Membership, (tenant_id, user.id)) is not None:
        raise HTTPException(status_code=409, detail="User is already a member of this workspace")

    subject: str | None = None
    display_name: str | None = None
    if settings.app_env == "production":
        if not settings.cognito_user_pool_id:
            raise HTTPException(status_code=503, detail="Cognito user pool is not configured")
        try:
            cognito = boto3.client("cognito-idp", region_name=settings.aws_region)
            result = cognito.admin_create_user(
                UserPoolId=settings.cognito_user_pool_id,
                Username=email,
                UserAttributes=[
                    {"Name": "email", "Value": email},
                    {"Name": "email_verified", "Value": "true"},
                ],
                DesiredDeliveryMediums=["EMAIL"],
            )
            attrs = {item["Name"]: item["Value"] for item in result["User"].get("Attributes", [])}
            subject = attrs.get("sub")
            display_name = attrs.get("name")
            if not subject:
                raise HTTPException(
                    status_code=502, detail="Cognito invitation did not return a user identity"
                )
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code")
            if code == "UsernameExistsException":
                try:
                    existing = cognito.admin_get_user(
                        UserPoolId=settings.cognito_user_pool_id, Username=email
                    )
                    subject = next(
                        (
                            item["Value"]
                            for item in existing.get("UserAttributes", [])
                            if item["Name"] == "sub"
                        ),
                        None,
                    )
                except ClientError as lookup_error:
                    raise HTTPException(
                        status_code=502, detail="Cognito user lookup failed"
                    ) from lookup_error
                if not subject:
                    raise HTTPException(
                        status_code=502, detail="Cognito user has no subject identifier"
                    ) from exc
            else:
                raise HTTPException(status_code=502, detail="Cognito invitation failed") from exc
    elif user is None:
        user = User(email=email)
        db.add(user)
        db.flush()
    if user is None:
        user = db.scalar(select(User).where(User.identity_subject == subject))
    if user is None:
        user = User(email=email, identity_subject=subject, display_name=display_name)
        db.add(user)
        db.flush()
    elif subject and not user.identity_subject:
        user.identity_subject = subject
    membership = Membership(tenant_id=tenant_id, user_id=user.id, role=payload.role)
    db.add(membership)
    db.add(
        MembershipAuditEvent(
            tenant_id=tenant_id,
            actor_id=actor.user_id,
            target_user_id=user.id,
            event_type="member_invited",
            details={"email": email, "role": payload.role},
        )
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409, detail="User membership conflicts with existing data"
        ) from exc
    return MemberRead(
        user_id=user.id, email=user.email, display_name=user.display_name, role=membership.role
    )


@router.patch("/tenants/{tenant_id}/members/{user_id}", response_model=MemberRead)
def update_member_role(
    tenant_id: UUID,
    user_id: UUID,
    payload: MemberRoleUpdate,
    actor: Annotated[Membership, Depends(require_tenant_roles("admin"))],
    db: Annotated[Session, Depends(get_session)],
) -> MemberRead:
    tenant = db.scalar(select(Tenant).where(Tenant.id == tenant_id).with_for_update())
    membership = db.get(Membership, (tenant_id, user_id))
    if tenant is None or membership is None:
        raise HTTPException(status_code=404, detail="Workspace member not found")
    if membership.role == "admin" and payload.role != "admin":
        admins = (
            db.scalar(
                select(func.count())
                .select_from(Membership)
                .where(Membership.tenant_id == tenant_id, Membership.role == "admin")
            )
            or 0
        )
        if admins <= 1:
            raise HTTPException(
                status_code=409, detail="The workspace must retain at least one admin"
            )
    before = membership.role
    membership.role = payload.role
    db.add(
        MembershipAuditEvent(
            tenant_id=tenant_id,
            actor_id=actor.user_id,
            target_user_id=user_id,
            event_type="member_role_changed",
            details={"from": before, "to": payload.role},
        )
    )
    db.commit()
    user = db.get(User, user_id)
    assert user is not None
    return MemberRead(
        user_id=user.id, email=user.email, display_name=user.display_name, role=membership.role
    )


@router.delete("/tenants/{tenant_id}/members/{user_id}", status_code=204)
def remove_member(
    tenant_id: UUID,
    user_id: UUID,
    actor: Annotated[Membership, Depends(require_tenant_roles("admin"))],
    db: Annotated[Session, Depends(get_session)],
) -> Response:
    tenant = db.scalar(select(Tenant).where(Tenant.id == tenant_id).with_for_update())
    membership = db.get(Membership, (tenant_id, user_id))
    if tenant is None or membership is None:
        raise HTTPException(status_code=404, detail="Workspace member not found")
    if membership.role == "admin":
        admins = (
            db.scalar(
                select(func.count())
                .select_from(Membership)
                .where(Membership.tenant_id == tenant_id, Membership.role == "admin")
            )
            or 0
        )
        if admins <= 1:
            raise HTTPException(
                status_code=409, detail="The workspace must retain at least one admin"
            )
    db.add(
        MembershipAuditEvent(
            tenant_id=tenant_id,
            actor_id=actor.user_id,
            target_user_id=user_id,
            event_type="member_removed",
            details={"role": membership.role},
        )
    )
    db.delete(membership)
    db.commit()
    return Response(status_code=204)
