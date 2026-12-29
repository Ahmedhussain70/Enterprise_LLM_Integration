from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.core.app_container import get_audit_service, get_codegen_service, get_command_engine_service
from app.core.exceptions import AppError
from app.infrastructure.codegen.generator import CodeGeneratorService
from app.services.admin.audit_service import AuditService
from app.services.admin.command_engine_service import CommandEngineService
from app.services.admin.schemas import ApprovalDecisionRequest, CommandSubmitRequest
from app.services.auth_service import AuthenticatedUser, require_admin

router = APIRouter(tags=["Admin - Commands & Executions"])


@router.get("/commands")
async def list_supported_commands(
    service: CommandEngineService = Depends(get_command_engine_service),
):
    return {"commands": service.list_commands()}


@router.post("/commands/execute", status_code=202)
async def submit_command(
    payload: CommandSubmitRequest,
    user: AuthenticatedUser = Depends(require_admin),
    service: CommandEngineService = Depends(get_command_engine_service),
):
    return await service.submit(payload, actor_id=user.user_id, actor_role=user.role)


@router.post("/codegen/preview")
async def preview_codegen(
    action: str = Query(...),
    system_key: str = Query(...),
    endpoint_name: str = Query(default=""),
    path: str = Query(default=""),
    method: str = Query(default="GET"),
    codegen: CodeGeneratorService = Depends(get_codegen_service),
):
    return codegen.preview_action(
        action,
        system_key=system_key,
        endpoint_name=endpoint_name,
        path=path,
        method=method,
    )


@router.post("/codegen/apply")
async def apply_codegen(
    action: str = Query(...),
    system_key: str = Query(...),
    pascal_name: str = Query(default=""),
    endpoint_name: str = Query(default=""),
    path: str = Query(default=""),
    method: str = Query(default="GET"),
    user: AuthenticatedUser = Depends(require_admin),
    codegen: CodeGeneratorService = Depends(get_codegen_service),
    audit: AuditService = Depends(get_audit_service),
):
    """Generate or update actual project folders/files via extend.py."""
    res = codegen.apply_to_workspace(
        action,
        system_key=system_key,
        pascal_name=pascal_name,
        endpoint_name=endpoint_name,
        path=path,
        method=method,
    )
    audit.record_audit(
        actor_id=user.user_id,
        actor_role=user.role,
        action=f"codegen.apply.{action}",
        resource_type="codegen",
        resource_id=system_key,
        after={"endpoint": endpoint_name, "path": path, "success": res["success"]},
    )
    if not res["success"]:
        raise AppError(
            res["stderr"] or res["stdout"] or "Code generation failed.",
            status_code=400,
            error_code="codegen_failed",
        )
    return res


@router.get("/executions")
async def list_executions(
    status: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    service: CommandEngineService = Depends(get_command_engine_service),
):
    return {"items": service.list_jobs(status_filter=status, limit=limit)}


@router.get("/executions/{job_id}")
async def get_execution(
    job_id: int,
    service: CommandEngineService = Depends(get_command_engine_service),
):
    return service.get_job(job_id)


@router.post("/executions/{job_id}/approval")
async def decide_execution_approval(
    job_id: int,
    payload: ApprovalDecisionRequest,
    user: AuthenticatedUser = Depends(require_admin),
    service: CommandEngineService = Depends(get_command_engine_service),
):
    return await service.decide_approval(
        job_id, payload, actor_id=user.user_id, actor_role=user.role
    )


@router.post("/executions/{job_id}/rollback")
async def rollback_execution(
    job_id: int,
    user: AuthenticatedUser = Depends(require_admin),
    service: CommandEngineService = Depends(get_command_engine_service),
):
    return service.rollback_job(job_id, actor_id=user.user_id, actor_role=user.role)
