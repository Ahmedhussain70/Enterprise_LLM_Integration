from __future__ import annotations

from fastapi import APIRouter, Depends

from app.core.app_container import get_dynamic_executor_service
from app.services.admin.dynamic_executor_service import DynamicExecutorService
from app.services.admin.schemas import DynamicExecuteRequest
from app.services.auth_service import AuthenticatedUser, require_admin

router = APIRouter(prefix="/executor", tags=["Admin - Dynamic Executor"])


@router.post("/execute")
async def execute_dynamic_endpoint(
    payload: DynamicExecuteRequest,
    user: AuthenticatedUser = Depends(require_admin),
    service: DynamicExecutorService = Depends(get_dynamic_executor_service),
):
    return await service.execute_endpoint(
        endpoint_id=payload.endpoint_id,
        params=payload.params,
        body=payload.body,
        actor=user.username,
        user_role=user.role,
    )
