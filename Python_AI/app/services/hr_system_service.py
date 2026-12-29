from __future__ import annotations

from typing import Any

from app.services.pagination import validate_dict
from app.systems.hr_system.client import HRSystemClient
from app.systems.hr_system.schemas import HRSystemItemResponse
from app.systems.base.schemas import PaginatedResponse


class HRSystemService:
    """Business domain service for HRSystem."""

    def __init__(self, client: HRSystemClient) -> None:
        self._client = client

    async def get_items(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        access_token: str | None = None,
        response_language: str = "en",
    ) -> dict[str, Any]:
        data = await self._client.get_items(
            page=page,
            page_size=page_size,
            access_token=access_token,
            response_language=response_language,
        )
        return validate_dict(PaginatedResponse, data)

    async def get_item_by_id(
        self,
        item_id: int,
        *,
        access_token: str | None = None,
        response_language: str = "en",
    ) -> dict[str, Any]:
        data = await self._client.get_item_by_id(
            item_id=item_id,
            access_token=access_token,
            response_language=response_language,
        )
        return validate_dict(HRSystemItemResponse, data)

    async def get_all(
        self,
        *,
        emp_id: str | None = None,
        name: str | None = None,
        disc: str | None = None,
        access_token: str | None = None,
        response_language: str = "en",
    ) -> dict[str, Any]:
        data = await self._client.get_all(
            emp_id=emp_id,
            name=name,
            disc=disc,
            access_token=access_token,
            response_language=response_language,
        )
        return validate_dict(AllResponse, data)
