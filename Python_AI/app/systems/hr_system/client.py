from __future__ import annotations

from typing import Any

from app.systems.hr_system.endpoints import HRSystemEndpoints
from app.systems.base.client import BaseSystemClient


class HRSystemClient(BaseSystemClient):
    """Dedicated HTTP client for HRSystem API endpoints."""

    async def get_items(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        access_token: str | None = None,
        response_language: str = "en",
    ) -> dict[str, Any]:
        return await self._get(
            HRSystemEndpoints.ITEMS,
            {"page": page, "pageSize": page_size},
            access_token=access_token,
            response_language=response_language,
        )

    async def get_item_by_id(
        self,
        item_id: int,
        *,
        access_token: str | None = None,
        response_language: str = "en",
    ) -> dict[str, Any]:
        return await self._get(
            HRSystemEndpoints.ITEM_BY_ID.format(item_id=item_id),
            access_token=access_token,
            response_language=response_language,
        )

    async def get_all(
        self,
        *,
        emp_id: str | None = None,
        name: str | None = None,
        disc: str | None = None,
        access_token: str | None = None,
        response_language: str = "en",
    ) -> dict[str, Any]:
        return await self._get(
            HRSystemEndpoints.ALL,
            params={k: v for k, v in {"emp_id": emp_id, "name": name, "disc": disc}.items() if v is not None},
            access_token=access_token,
            response_language=response_language,
        )
