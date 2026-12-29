from __future__ import annotations

from fastapi import APIRouter, Depends

from app.core.app_container import get_skill_management_service
from app.services.admin.schemas import SkillCreateRequest, SkillUpdateRequest
from app.services.admin.skill_management_service import SkillManagementService
from app.services.auth_service import AuthenticatedUser, require_admin

router = APIRouter(prefix="/skills", tags=["Admin - Skills"])


@router.get("")
async def list_skills(
    service: SkillManagementService = Depends(get_skill_management_service),
):
    return {"items": service.list_skills()}


@router.post("", status_code=201)
async def create_skill(
    payload: SkillCreateRequest,
    user: AuthenticatedUser = Depends(require_admin),
    service: SkillManagementService = Depends(get_skill_management_service),
):
    return service.create_skill(payload, actor_id=user.user_id, actor_role=user.role)


@router.get("/{skill_id}")
async def get_skill(
    skill_id: int,
    service: SkillManagementService = Depends(get_skill_management_service),
):
    return service.get_skill(skill_id)


@router.patch("/{skill_id}")
async def update_skill(
    skill_id: int,
    payload: SkillUpdateRequest,
    user: AuthenticatedUser = Depends(require_admin),
    service: SkillManagementService = Depends(get_skill_management_service),
):
    return service.update_skill(skill_id, payload, actor_id=user.user_id, actor_role=user.role)


@router.delete("/{skill_id}")
async def delete_skill(
    skill_id: int,
    user: AuthenticatedUser = Depends(require_admin),
    service: SkillManagementService = Depends(get_skill_management_service),
):
    return service.delete_skill(skill_id, actor_id=user.user_id, actor_role=user.role)


@router.post("/{skill_id}/test")
async def test_skill(
    skill_id: int,
    service: SkillManagementService = Depends(get_skill_management_service),
):
    return service.test_skill(skill_id)
