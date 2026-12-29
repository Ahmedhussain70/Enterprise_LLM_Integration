from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient

from app.ai.workflows.question_workflow import QuestionWorkflow
from app.core.app_container import build_container
from app.core.config import Settings
from app.main import create_app


class PlatformAuthTests(unittest.TestCase):
    def setUp(self) -> None:
        self.settings = Settings(
            _env_file=None,
            platform_db_path=":memory:",
            auth_jwt_secret="platform-auth-test-secret-2026",
            ai_provider="gemini",
            gemini_api_key="test-gemini-key",
        )
        self.container = build_container(self.settings)
        self.app = create_app(cfg=self.settings, container=self.container)
        self.client_ctx = TestClient(self.app)
        self.client = self.client_ctx.__enter__()

        # Bootstrap admin & regular user directly in PlatformDatabase
        self.admin_user = self.container.auth_service.create_user(
            name="Platform Admin",
            email="admin@company.com",
            password="AdminPassword123!",
            role_name="admin",
            is_active=True,
        )
        self.regular_user = self.container.auth_service.create_user(
            name="Regular User",
            email="user@company.com",
            password="UserPassword123!",
            role_name="user",
            is_active=True,
        )
        self.inactive_user = self.container.auth_service.create_user(
            name="Inactive User",
            email="inactive@company.com",
            password="InactivePassword123!",
            role_name="user",
            is_active=False,
        )

    def tearDown(self) -> None:
        self.client_ctx.__exit__(None, None, None)

    def test_01_login_success_sets_cookie_and_returns_db_role(self):
        res = self.client.post(
            "/api/v1/auth/login",
            json={"email": "admin@company.com", "password": "AdminPassword123!"},
        )
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertTrue(body["access_token"])
        self.assertEqual(body["user"]["role"], "admin")
        self.assertEqual(body["user"]["email"], "admin@company.com")
        self.assertIn("access_token", res.cookies)

        # Cookie alone authenticates /api/v1/auth/me
        me = self.client.get("/api/v1/auth/me")
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["role"], "admin")

    def test_02_invalid_credentials_and_inactive_user_rejected(self):
        bad = self.client.post(
            "/api/v1/auth/login",
            json={"email": "admin@company.com", "password": "WrongPassword"},
        )
        self.assertEqual(bad.status_code, 401)

        inactive = self.client.post(
            "/api/v1/auth/login",
            json={"email": "inactive@company.com", "password": "InactivePassword123!"},
        )
        self.assertEqual(inactive.status_code, 403)

    def test_03_logout_revokes_session_and_refresh_rotates_token(self):
        login_res = self.client.post(
            "/api/v1/auth/login",
            json={"email": "user@company.com", "password": "UserPassword123!"},
        )
        old_token = login_res.json()["access_token"]
        old_headers = {"Authorization": f"Bearer {old_token}"}

        ref = self.client.post("/api/v1/auth/refresh", headers=old_headers)
        self.assertEqual(ref.status_code, 200)
        new_token = ref.json()["access_token"]
        self.assertNotEqual(old_token, new_token)

        # Old token was revoked on refresh
        self.assertEqual(self.client.get("/api/v1/auth/me", headers=old_headers).status_code, 401)

        # New token works, then logout revokes it
        new_headers = {"Authorization": f"Bearer {new_token}"}
        self.assertEqual(self.client.get("/api/v1/auth/me", headers=new_headers).status_code, 200)

        out = self.client.post("/api/v1/auth/logout", headers=new_headers)
        self.assertEqual(out.status_code, 200)
        self.assertEqual(self.client.get("/api/v1/auth/me", headers=new_headers).status_code, 401)

    def test_04_expired_token_rejected(self):
        expired = self.container.auth_service.create_access_token(
            user_id=str(self.regular_user["id"]),
            username="Regular User",
            email="user@company.com",
            role="user",
            ttl_seconds=-10,
        )
        res = self.client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {expired}"},
        )
        self.assertEqual(res.status_code, 401)

    def test_05_unauthenticated_chatbot_and_admin_rejected(self):
        self.assertEqual(self.client.post("/ask", json={"question": "Total revenue"}).status_code, 401)
        self.assertEqual(self.client.post("/api/v1/ask", json={"question": "Total revenue"}).status_code, 401)
        self.assertEqual(
            self.client.post(
                "/knowledge/ingest",
                json={"document_id": "d1", "text": "policy text"},
            ).status_code,
            401,
        )
        self.assertEqual(self.client.get("/api/v1/admin/systems").status_code, 401)
        self.assertEqual(self.client.get("/api/v1/admin/users").status_code, 401)

    def test_06_role_based_access_chatbot_and_privilege_escalation_prevention(self):
        # Stub workflow dependencies so /ask executes without live Gemini/.NET
        self.container.cache_service = SimpleNamespace(
            get_conversation_state=AsyncMock(return_value=None),
            save_conversation_state=AsyncMock(return_value=None),
            delete_conversation_state=AsyncMock(return_value=None),
            get_answer_cache=AsyncMock(return_value=None),
            set_answer_cache=AsyncMock(return_value=False),
            get_data_cache=AsyncMock(return_value={"netProfit": 500}),
            set_data_cache=AsyncMock(return_value=None),
        )
        self.container.knowledge_service = SimpleNamespace(
            find_similar_questions=AsyncMock(return_value=[]),
            retrieve_knowledge=AsyncMock(return_value=[]),
            save_question_example=AsyncMock(return_value=None),
        )
        stub_provider = SimpleNamespace(
            name="gemini",
            understand_question=AsyncMock(
                return_value={
                    "status": "ready",
                    "intent": "financial_analysis",
                    "tool_name": "get_income_statement",
                    "metrics": ["net_profit"],
                    "period": {"start_date": "2026-01-01", "end_date": "2026-01-31"},
                    "parameters": {"from": "2026-01-01", "to": "2026-01-31"},
                    "missing_fields": [],
                    "clarification_question": None,
                }
            ),
            generate_answer=AsyncMock(return_value="Net profit is 500."),
        )
        self.container.ai_provider_factory.register_provider("gemini", stub_provider)
        self.container.question_workflow = QuestionWorkflow(
            settings=self.settings,
            provider_factory=self.container.ai_provider_factory,
            knowledge_service=self.container.knowledge_service,
            cache_service=self.container.cache_service,
            tool_registry=self.container.tool_registry,
        )

        # Log in as regular user
        user_login = self.client.post(
            "/api/v1/auth/login",
            json={"email": "user@company.com", "password": "UserPassword123!"},
        )
        user_headers = {"Authorization": f"Bearer {user_login.json()['access_token']}"}

        # Regular user CAN use /ask
        ask_res = self.client.post(
            "/api/v1/ask",
            headers=user_headers,
            json={
                "question": "What is net profit for Jan 2026?",
                # Even if client injects a fake admin auth_context, backend ignores it
                "auth_context": {"role": "admin"},
            },
        )
        self.assertEqual(ask_res.status_code, 200)
        self.assertEqual(ask_res.json()["status"], "ok")

        # Regular user CANNOT access Admin APIs or promote themselves
        self.assertEqual(self.client.get("/api/v1/admin/systems", headers=user_headers).status_code, 403)
        self.assertEqual(
            self.client.patch(
                f"/api/v1/admin/users/{self.regular_user['id']}",
                headers=user_headers,
                json={"role": "admin"},
            ).status_code,
            403,
        )

        # Admin CAN manage users and register admin-only tools
        admin_login = self.client.post(
            "/api/v1/auth/login",
            json={"email": "admin@company.com", "password": "AdminPassword123!"},
        )
        admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}
        users_res = self.client.get("/api/v1/admin/users", headers=admin_headers)
        self.assertEqual(users_res.status_code, 200)
        self.assertGreaterEqual(len(users_res.json()["items"]), 3)

        # Deactivating user immediately invalidates their existing token
        deact = self.client.patch(
            f"/api/v1/admin/users/{self.regular_user['id']}",
            headers=admin_headers,
            json={"is_active": False},
        )
        self.assertEqual(deact.status_code, 200)
        self.assertEqual(self.client.get("/api/v1/auth/me", headers=user_headers).status_code, 401)

    def test_07_tool_authorization_blocks_admin_tool_for_regular_user(self):
        systems = self.container.system_registry_service.list_systems()
        acc_id = next(s["id"] for s in systems if s["system_key"] == "accounting")
        self.container.platform_db.execute(
            """
            INSERT INTO tool_registrations (
                tool_name, system_id, endpoint_id, description,
                input_schema_json, allowed_roles_json, is_enabled, is_builtin,
                created_at, updated_at
            ) VALUES ('admin_only_tool', ?, NULL, 'Restricted', '{}', '["admin"]', 1, 0, '2026-01-01', '2026-01-01')
            """,
            (acc_id,),
        )
        self.assertNotIn("admin_only_tool", self.container.tool_registry.get_tools(user_role="user"))
        self.assertIn("admin_only_tool", self.container.tool_registry.get_tools(user_role="admin"))

    def test_08_login_page_served(self):
        r = self.client.get("/login")
        self.assertEqual(r.status_code, 200)
        self.assertIn("AI Platform Sign In", r.text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
