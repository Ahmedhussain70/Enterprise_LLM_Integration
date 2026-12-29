from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request

from app.api.v1.dynamic_loader import register_system_router_on_app
from app.core.app_container import get_endpoint_management_service, get_system_registry_service
from app.services.admin.endpoint_management_service import EndpointManagementService
from app.services.admin.schemas import EndpointCreateRequest, EndpointUpdateRequest
from app.services.admin.system_registry_service import SystemRegistryService
from app.services.auth_service import AuthenticatedUser, require_admin

router = APIRouter(tags=["Admin - Endpoints"])


@router.get("/systems/{system_id}/endpoints")
async def list_system_endpoints(
    system_id: int,
    service: EndpointManagementService = Depends(get_endpoint_management_service),
):
    return {"items": service.list_by_system(system_id)}


@router.post("/systems/{system_id}/endpoints", status_code=201)
async def create_endpoint(
    system_id: int,
    payload: EndpointCreateRequest,
    request: Request,
    user: AuthenticatedUser = Depends(require_admin),
    service: EndpointManagementService = Depends(get_endpoint_management_service),
    system_service: SystemRegistryService = Depends(get_system_registry_service),
):
    created = service.create_endpoint(
        system_id, payload, actor_id=user.user_id, actor_role=user.role
    )
    if payload.sync_filesystem:
        sys_info = system_service.get_system_details(system_id)["system"]
        if not sys_info.get("is_builtin"):
            created["router_registration"] = register_system_router_on_app(
                request.app, sys_info["system_key"]
            )
    return created


@router.get("/endpoints/{endpoint_id}")
async def get_endpoint(
    endpoint_id: int,
    service: EndpointManagementService = Depends(get_endpoint_management_service),
):
    return service.get_endpoint(endpoint_id)


@router.patch("/endpoints/{endpoint_id}")
async def update_endpoint(
    endpoint_id: int,
    payload: EndpointUpdateRequest,
    user: AuthenticatedUser = Depends(require_admin),
    service: EndpointManagementService = Depends(get_endpoint_management_service),
):
    return service.update_endpoint(
        endpoint_id, payload, actor_id=user.user_id, actor_role=user.role
    )


@router.get("/endpoints/{endpoint_id}/dependencies")
async def check_endpoint_dependencies(
    endpoint_id: int,
    service: EndpointManagementService = Depends(get_endpoint_management_service),
):
    return service.check_dependencies(endpoint_id)


@router.delete("/endpoints/{endpoint_id}")
async def delete_endpoint(
    endpoint_id: int,
    confirm_cascade: bool = Query(default=False),
    user: AuthenticatedUser = Depends(require_admin),
    service: EndpointManagementService = Depends(get_endpoint_management_service),
):
    return service.delete_endpoint(
        endpoint_id,
        confirm_cascade=confirm_cascade,
        actor_id=user.user_id,
        actor_role=user.role,
    )
