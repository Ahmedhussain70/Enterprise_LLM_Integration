from __future__ import annotations

import unittest
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.app_container import build_container
from app.main import create_app
from app.services.hr_system_service import HRSystemService
from app.systems.hr_system.client import HRSystemClient
from app.systems.hr_system.endpoints import HRSystemEndpoints


class HRSystemSystemTests(unittest.IsolatedAsyncioTestCase):
    async def test_client_calls_endpoints_with_injected_http(self):
        mock_http = AsyncMock()
        mock_http.get = AsyncMock(return_value={"id": 1, "name": "Sample"})
        client = HRSystemClient(mock_http)

        await client.get_item_by_id(1, access_token="tok")
        mock_http.get.assert_awaited_once_with(
            HRSystemEndpoints.ITEM_BY_ID.format(item_id=1),
            params=None,
            access_token="tok",
            response_language="en",
        )

    def test_v1_routes_registered(self):
        cfg = Settings(_env_file=None, gemini_api_key="", anthropic_api_key="")
        container = build_container(cfg)
        container.hr_system_service = AsyncMock(spec=HRSystemService)
        container.hr_system_service.get_items = AsyncMock(
            return_value={"totalCount": 0, "page": 1, "pageSize": 20, "totalPages": 0, "items": []}
        )
        app = create_app(cfg=cfg, container=container)
        with TestClient(app) as client:
            res = client.get("/api/v1/hr_system/items")
            self.assertEqual(res.status_code, 200)


if __name__ == "__main__":
    unittest.main(verbosity=2)
