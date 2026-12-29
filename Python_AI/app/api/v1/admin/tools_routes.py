from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends

from app.core.app_container import get_dynamic_tool_service
from app.services.admin.dynamic_tool_service import DynamicToolService
from app.services.admin.schemas import ToolCreateRequest, ToolUpdateRequest
from app.services.auth_service import AuthenticatedUser, require_admin

router = APIRouter(prefix="/tools", tags=["Admin - Tools"])


@router.get("")
async def list_tools(
    service: DynamicToolService = Depends(get_dynamic_tool_service),
):
    return {"items": service.list_tools()}


@router.post("", status_code=201)
async def create_tool(
    payload: ToolCreateRequest,
    user: AuthenticatedUser = Depends(require_admin),
    service: DynamicToolService = Depends(get_dynamic_tool_service),
):
    return service.create_tool(payload, actor_id=user.user_id, actor_role=user.role)


@router.get("/{tool_id}")
async def get_tool(
    tool_id: int,
    service: DynamicToolService = Depends(get_dynamic_tool_service),
):
    return service.get_tool(tool_id)


@router.patch("/{tool_id}")
async def update_tool(
    tool_id: int,
    payload: ToolUpdateRequest,
    user: AuthenticatedUser = Depends(require_admin),
    service: DynamicToolService = Depends(get_dynamic_tool_service),
):
    return service.update_tool(tool_id, payload, actor_id=user.user_id, actor_role=user.role)


@router.delete("/{tool_id}")
async def delete_tool(
    tool_id: int,
    user: AuthenticatedUser = Depends(require_admin),
    service: DynamicToolService = Depends(get_dynamic_tool_service),
):
    return service.delete_tool(tool_id, actor_id=user.user_id, actor_role=user.role)


@router.post("/{tool_id}/test")
async def test_tool(
    tool_id: int,
    params: dict[str, Any] = Body(default_factory=dict),
    user: AuthenticatedUser = Depends(require_admin),
    service: DynamicToolService = Depends(get_dynamic_tool_service),
):
    return await service.test_tool(
        tool_id, params=params, actor=user.username, user_role=user.role
    )
