from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.core.app_container import get_hr_system_service
from app.services.hr_system_service import HRSystemService

router = APIRouter(tags=["HRSystem"])


# Static sub-paths must precede /{item_id}
@router.get("/items")
async def get_items(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, alias="pageSize", ge=1, le=100),
    service: HRSystemService = Depends(get_hr_system_service),
):
    return await service.get_items(page=page, page_size=page_size)


@router.get("/items/{item_id}")
async def get_item_by_id(
    item_id: int,
    service: HRSystemService = Depends(get_hr_system_service),
):
    return await service.get_item_by_id(item_id=item_id)


@router.get("/api/hr/all")
async def get_all(
    emp_id: str | None = Query(default=None),
    name: str | None = Query(default=None),
    disc: str | None = Query(default=None),
    service: HRSystemService = Depends(get_hr_system_service),
):
    return await service.get_all(
        emp_id=emp_id,
        name=name,
        disc=disc,
    )
