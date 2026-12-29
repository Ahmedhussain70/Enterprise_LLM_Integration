from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request

from app.api.v1.dynamic_loader import is_system_router_registered, register_system_router_on_app
from app.core.app_container import get_system_registry_service
from app.services.admin.schemas import SystemCreateRequest, SystemUpdateRequest
from app.services.admin.system_registry_service import SystemRegistryService
from app.services.auth_service import AuthenticatedUser, require_admin

router = APIRouter(prefix="/systems", tags=["Admin - Systems"])


@router.get("")
async def list_systems(
    service: SystemRegistryService = Depends(get_system_registry_service),
):
    return {"items": service.list_systems()}


@router.get("/{system_id}")
async def get_system_details(
    system_id: int,
    request: Request,
    service: SystemRegistryService = Depends(get_system_registry_service),
):
    details = service.get_system_details(system_id)
    sys_key = details["system"]["system_key"]
    details["system"]["router_registered"] = is_system_router_registered(request.app, sys_key)
    return details


@router.post("", status_code=201)
async def create_system(
    payload: SystemCreateRequest,
    request: Request,
    user: AuthenticatedUser = Depends(require_admin),
    service: SystemRegistryService = Depends(get_system_registry_service),
):
    created = service.create_system(payload, actor_id=user.user_id, actor_role=user.role)
    if payload.sync_filesystem:
        created["router_registration"] = register_system_router_on_app(
            request.app, created["system_key"]
        )
    return created


@router.patch("/{system_id}")
async def update_system(
    system_id: int,
    payload: SystemUpdateRequest,
    user: AuthenticatedUser = Depends(require_admin),
    service: SystemRegistryService = Depends(get_system_registry_service),
):
    return service.update_system(system_id, payload, actor_id=user.user_id, actor_role=user.role)


@router.get("/{system_id}/dependencies")
async def check_system_dependencies(
    system_id: int,
    service: SystemRegistryService = Depends(get_system_registry_service),
):
    return service.check_dependencies(system_id)


@router.get("/{system_id}/removal-preview")
async def preview_system_removal(
    system_id: int,
    user: AuthenticatedUser = Depends(require_admin),
    service: SystemRegistryService = Depends(get_system_registry_service),
):
    return service.preview_system_removal(system_id)


@router.delete("/{system_id}")
async def delete_system(
    system_id: int,
    confirm_cascade: bool = Query(default=False),
    user: AuthenticatedUser = Depends(require_admin),
    service: SystemRegistryService = Depends(get_system_registry_service),
):
    return service.delete_system(
        system_id,
        confirm_cascade=confirm_cascade,
        actor_id=user.user_id,
        actor_role=user.role,
    )
