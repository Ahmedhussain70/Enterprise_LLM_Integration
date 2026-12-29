from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.core.app_container import get_audit_service
from app.services.admin.audit_service import AuditService

router = APIRouter(prefix="/audit", tags=["Admin - Audit & Logs"])


@router.get("/logs")
async def list_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    service: AuditService = Depends(get_audit_service),
):
    return {"items": service.list_audit_logs(limit=limit)}


@router.get("/executions")
async def list_execution_logs(
    limit: int = Query(default=100, ge=1, le=500),
    service: AuditService = Depends(get_audit_service),
):
    return {"items": service.list_execution_logs(limit=limit)}
