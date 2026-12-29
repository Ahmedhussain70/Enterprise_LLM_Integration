from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.core.app_container import get_audit_service, get_auth_service
from app.services.admin.audit_service import AuditService
from app.services.auth_service import AuthenticatedUser, AuthService, require_admin

router = APIRouter(tags=["Admin - Users & Roles"])


class AdminUserCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=6, max_length=256)
    role: Literal["admin", "user"] = "user"
    is_active: bool = True


class AdminUserUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    role: Literal["admin", "user"] | None = None
    is_active: bool | None = None


@router.get("/roles")
async def list_roles(
    auth_service: AuthService = Depends(get_auth_service),
):
    return {"items": auth_service.list_roles()}


@router.get("/users")
async def list_users(
    auth_service: AuthService = Depends(get_auth_service),
):
    return {"items": auth_service.list_users()}


@router.post("/users", status_code=201)
async def create_user(
    payload: AdminUserCreateRequest,
    admin: AuthenticatedUser = Depends(require_admin),
    auth_service: AuthService = Depends(get_auth_service),
    audit: AuditService = Depends(get_audit_service),
):
    created = auth_service.create_user(
        name=payload.name,
        email=payload.email,
        password=payload.password,
        role_name=payload.role,
        is_active=payload.is_active,
    )
    audit.record_audit(
        actor_id=admin.user_id,
        actor_role=admin.role,
        action="user.create",
        resource_type="user",
        resource_id=str(created["id"]),
        after={"email": created["email"], "role": created["role"], "is_active": created["is_active"]},
    )
    return created


@router.patch("/users/{user_id}")
async def update_user(
    user_id: int,
    payload: AdminUserUpdateRequest,
    admin: AuthenticatedUser = Depends(require_admin),
    auth_service: AuthService = Depends(get_auth_service),
    audit: AuditService = Depends(get_audit_service),
):
    updated = auth_service.update_user(
        user_id,
        name=payload.name,
        role_name=payload.role,
        is_active=payload.is_active,
    )
    audit.record_audit(
        actor_id=admin.user_id,
        actor_role=admin.role,
        action="user.update",
        resource_type="user",
        resource_id=str(user_id),
        after={"role": updated["role"], "is_active": updated["is_active"]},
    )
    return updated
