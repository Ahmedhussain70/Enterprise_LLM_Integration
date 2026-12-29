from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.core.app_container import get_runtime_config_service
from app.services.admin.runtime_config_service import RuntimeConfigService
from app.services.admin.schemas import RuntimeConfigUpdateRequest
from app.services.auth_service import AuthenticatedUser, require_admin

router = APIRouter(prefix="/config", tags=["Admin - Runtime Config"])


@router.get("")
async def get_runtime_config(
    service: RuntimeConfigService = Depends(get_runtime_config_service),
):
    return service.get_public_config()


@router.patch("")
async def update_runtime_config(
    payload: RuntimeConfigUpdateRequest,
    user: AuthenticatedUser = Depends(require_admin),
    service: RuntimeConfigService = Depends(get_runtime_config_service),
):
    return service.update_config(payload, actor_id=user.user_id, actor_role=user.role)


@router.get("/history")
async def list_config_history(
    limit: int = Query(default=50, ge=1, le=200),
    service: RuntimeConfigService = Depends(get_runtime_config_service),
):
    return {"items": service.list_history(limit=limit)}
