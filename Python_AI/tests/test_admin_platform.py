from __future__ import annotations

import unittest
from unittest.mock import AsyncMock

import httpx
from fastapi.testclient import TestClient

from app.core.app_container import build_container
from app.core.config import Settings
from app.infrastructure.security.ssrf import SSRFValidationError, validate_external_url
from app.main import create_app


class AdminPlatformTests(unittest.TestCase):
    def setUp(self) -> None:
        self.settings = Settings(
            _env_file=None,
            platform_db_path=":memory:",
            auth_jwt_secret="test-static-jwt-secret-key-2026",
            gemini_api_key="test-gemini-secret-do-not-expose",
            anthropic_api_key="",
            dotnet_api_token="test-dotnet-secret-do-not-expose",
            allowed_external_domains="localhost,127.0.0.1,api.partner.example",
            ssrf_allow_localhost=True,
        )
        self.container = build_container(self.settings)
        # Keep in-memory admin API tests isolated from real project files on disk
        self.container.system_registry_service._scaffolding = None
        self.container.endpoint_management_service._scaffolding = None
        self.app = create_app(cfg=self.settings, container=self.container)
        self.client_ctx = TestClient(self.app)
        self.client = self.client_ctx.__enter__()

        self.admin_token = self.container.auth_service.create_access_token(
            user_id="u-admin-1", username="alice_admin", role="admin"
        )
        self.user_token = self.container.auth_service.create_access_token(
            user_id="u-user-1", username="bob_user", role="user"
        )
        self.admin_headers = {"Authorization": f"Bearer {self.admin_token}"}
        self.user_headers = {"Authorization": f"Bearer {self.user_token}"}

    def tearDown(self) -> None:
        self.client_ctx.__exit__(None, None, None)

    def test_01_auth_and_rbac_enforcement(self):
        # Unauthenticated -> 401
        self.assertEqual(self.client.get("/api/v1/auth/me").status_code, 401)
        for method, path in [
            ("GET", "/api/v1/admin/systems"),
            ("POST", "/api/v1/admin/systems"),
            ("GET", "/api/v1/admin/skills"),
            ("GET", "/api/v1/admin/tools"),
            ("GET", "/api/v1/admin/executions"),
            ("GET", "/api/v1/admin/config"),
            ("GET", "/api/v1/admin/audit/logs"),
        ]:
            res = self.client.request(method, path)
            self.assertEqual(res.status_code, 401, f"Expected 401 for {method} {path}")

        # Authenticated non-admin -> 403
        me_user = self.client.get("/api/v1/auth/me", headers=self.user_headers)
        self.assertEqual(me_user.status_code, 200)
        self.assertEqual(me_user.json()["role"], "user")

        for method, path in [
            ("GET", "/api/v1/admin/systems"),
            ("POST", "/api/v1/admin/systems"),
            ("GET", "/api/v1/admin/skills"),
            ("GET", "/api/v1/admin/tools"),
            ("POST", "/api/v1/admin/executor/execute"),
            ("POST", "/api/v1/admin/commands/execute"),
            ("GET", "/api/v1/admin/config"),
            ("GET", "/api/v1/admin/audit/logs"),
        ]:
            res = self.client.request(method, path, headers=self.user_headers)
            self.assertEqual(res.status_code, 403, f"Expected 403 for {method} {path}")

        # Admin -> 200
        me_admin = self.client.get("/api/v1/auth/me", headers=self.admin_headers)
        self.assertEqual(me_admin.status_code, 200)
        self.assertEqual(me_admin.json()["role"], "admin")

    def test_02_systems_listing_details_and_dependency_safe_delete(self):
        res = self.client.get("/api/v1/admin/systems", headers=self.admin_headers)
        self.assertEqual(res.status_code, 200)
        keys = {s["system_key"] for s in res.json()["items"]}
        self.assertEqual(keys, {"accounting", "inventory", "orders", "ai_context"})

        acc_sys = next(s for s in res.json()["items"] if s["system_key"] == "accounting")
        self.assertGreaterEqual(acc_sys["registered_endpoints"], 14)

        details = self.client.get(f"/api/v1/admin/systems/{acc_sys['id']}", headers=self.admin_headers)
        self.assertEqual(details.status_code, 200)
        self.assertGreaterEqual(len(details.json()["endpoints"]), 14)

        # Create new custom system
        create_res = self.client.post(
            "/api/v1/admin/systems",
            headers=self.admin_headers,
            json={
                "system_key": "crm",
                "name": "CRM System",
                "description": "Customer management",
                "base_url": "http://localhost:5099",
                "auth_scheme": "none",
            },
        )
        self.assertEqual(create_res.status_code, 201)
        crm_id = create_res.json()["id"]

        # Edit system
        patch_res = self.client.patch(
            f"/api/v1/admin/systems/{crm_id}",
            headers=self.admin_headers,
            json={"name": "CRM Enterprise", "is_enabled": False},
        )
        self.assertEqual(patch_res.status_code, 200)
        self.assertEqual(patch_res.json()["name"], "CRM Enterprise")
        self.assertFalse(patch_res.json()["is_enabled"])

        # Add endpoint + tool under CRM
        ep_res = self.client.post(
            f"/api/v1/admin/systems/{crm_id}/endpoints",
            headers=self.admin_headers,
            json={
                "name": "list_leads",
                "method": "GET",
                "path": "/api/crm/leads",
                "register_as_tool": True,
            },
        )
        self.assertEqual(ep_res.status_code, 201)

        # Delete without confirm_cascade -> 409 conflict with dependency list
        del_fail = self.client.delete(f"/api/v1/admin/systems/{crm_id}", headers=self.admin_headers)
        self.assertEqual(del_fail.status_code, 409)
        self.assertEqual(len(del_fail.json()["details"]["endpoints"]), 1)

        # Delete with confirm_cascade=true -> succeeds
        del_ok = self.client.delete(
            f"/api/v1/admin/systems/{crm_id}?confirm_cascade=true",
            headers=self.admin_headers,
        )
        self.assertEqual(del_ok.status_code, 200)
        self.assertTrue(del_ok.json()["deleted"])

    def test_03_endpoint_crud_and_no_orphaned_tools_on_delete(self):
        sys_res = self.client.post(
            "/api/v1/admin/systems",
            headers=self.admin_headers,
            json={
                "system_key": "fleet",
                "name": "Fleet System",
                "base_url": "http://localhost:5095",
            },
        )
        self.assertEqual(sys_res.status_code, 201)
        sys_id = sys_res.json()["id"]

        ep_res = self.client.post(
            f"/api/v1/admin/systems/{sys_id}/endpoints",
            headers=self.admin_headers,
            json={
                "name": "vehicles",
                "method": "GET",
                "path": "/api/fleet/vehicles",
                "register_as_tool": True,
                "tool_name": "fleet_vehicles",
            },
        )
        self.assertEqual(ep_res.status_code, 201)
        ep_id = ep_res.json()["id"]

        # Edit endpoint
        upd = self.client.patch(
            f"/api/v1/admin/endpoints/{ep_id}",
            headers=self.admin_headers,
            json={"timeout_seconds": 15.0, "description": "All fleet vehicles"},
        )
        self.assertEqual(upd.status_code, 200)
        self.assertEqual(upd.json()["timeout_seconds"], 15.0)

        # Dependency check sees tool
        deps = self.client.get(
            f"/api/v1/admin/endpoints/{ep_id}/dependencies", headers=self.admin_headers
        )
        self.assertEqual(deps.status_code, 200)
        self.assertEqual(len(deps.json()["dependencies"]["tools"]), 1)

        # Delete blocked without confirmation
        self.assertEqual(
            self.client.delete(
                f"/api/v1/admin/endpoints/{ep_id}", headers=self.admin_headers
            ).status_code,
            409,
        )

        # Delete with confirm_cascade=true removes orphaned tool registration too
        del_ok = self.client.delete(
            f"/api/v1/admin/endpoints/{ep_id}?confirm_cascade=true",
            headers=self.admin_headers,
        )
        self.assertEqual(del_ok.status_code, 200)
        tools = self.client.get("/api/v1/admin/tools", headers=self.admin_headers).json()["items"]
        self.assertFalse(any(t["tool_name"] == "fleet_vehicles" for t in tools))

    def test_04_dynamic_executor_ssrf_and_delete_permission(self):
        # SSRF blocks private IP and cloud metadata
        with self.assertRaises(SSRFValidationError):
            validate_external_url("http://169.254.169.254/latest/meta-data", allowed_domains="", allow_localhost=True)
        with self.assertRaises(SSRFValidationError):
            validate_external_url("http://10.0.0.5:8080", allowed_domains="10.0.0.5", allow_localhost=True)

        # Mock primary SharedHTTPClient transport for dynamic execution
        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/api/accounting/overview":
                return httpx.Response(200, json={"revenue": 1000})
            return httpx.Response(200, json={"ok": True})

        self.container.http_client._client = httpx.AsyncClient(
            base_url="http://localhost:5085",
            transport=httpx.MockTransport(handler),
        )

        # Find accounting overview endpoint
        systems = self.client.get("/api/v1/admin/systems", headers=self.admin_headers).json()["items"]
        acc_id = next(s["id"] for s in systems if s["system_key"] == "accounting")
        eps = self.client.get(f"/api/v1/admin/systems/{acc_id}/endpoints", headers=self.admin_headers).json()["items"]
        overview_ep = next(e for e in eps if e["path"] == "/api/accounting/overview")

        exec_res = self.client.post(
            "/api/v1/admin/executor/execute",
            headers=self.admin_headers,
            json={"endpoint_id": overview_ep["id"], "params": {}},
        )
        self.assertEqual(exec_res.status_code, 200)
        self.assertEqual(exec_res.json()["data"], {"revenue": 1000})

        # Create DELETE endpoint without delete_permitted -> 403
        del_ep = self.client.post(
            f"/api/v1/admin/systems/{acc_id}/endpoints",
            headers=self.admin_headers,
            json={
                "name": "remove_draft",
                "method": "DELETE",
                "path": "/api/accounting/drafts/{id}",
                "delete_permitted": False,
            },
        ).json()
        blocked = self.client.post(
            "/api/v1/admin/executor/execute",
            headers=self.admin_headers,
            json={"endpoint_id": del_ep["id"], "params": {"id": 5}},
        )
        self.assertEqual(blocked.status_code, 403)

    def test_05_skills_and_role_filtered_dynamic_tools(self):
        # Role-based tool filtering in ToolRegistry
        systems = self.client.get("/api/v1/admin/systems", headers=self.admin_headers).json()["items"]
        acc_id = next(s["id"] for s in systems if s["system_key"] == "accounting")

        admin_only_tool = self.client.post(
            "/api/v1/admin/tools",
            headers=self.admin_headers,
            json={
                "tool_name": "admin_audit_export",
                "system_id": acc_id,
                "description": "Export audit ledger",
                "allowed_roles": ["admin"],
            },
        )
        self.assertEqual(admin_only_tool.status_code, 201)

        admin_catalog = self.container.tool_registry.get_tools(user_role="admin")
        user_catalog = self.container.tool_registry.get_tools(user_role="user")
        self.assertIn("admin_audit_export", admin_catalog)
        self.assertNotIn("admin_audit_export", user_catalog)

        # Skill CRUD + Test
        sk_res = self.client.post(
            "/api/v1/admin/skills",
            headers=self.admin_headers,
            json={
                "skill_key": "monthly-close",
                "name": "Monthly Close",
                "system_id": acc_id,
                "instructions": "Verify trial balance and income statement.",
                "required_tools": ["get_income_statement"],
                "required_endpoints": ["/api/accounting/income-statement"],
            },
        )
        self.assertEqual(sk_res.status_code, 201)
        sk_id = sk_res.json()["id"]

        test_sk = self.client.post(
            f"/api/v1/admin/skills/{sk_id}/test", headers=self.admin_headers
        )
        self.assertEqual(test_sk.status_code, 200)
        self.assertTrue(test_sk.json()["valid"])

    def test_06_command_approval_rollback_codegen_config_and_audit(self):
        # 1. Command Engine: submit -> AWAITING_APPROVAL -> APPROVED -> COMPLETED -> ROLLED_BACK
        submit_res = self.client.post(
            "/api/v1/admin/commands/execute",
            headers=self.admin_headers,
            json={
                "command_type": "add_system",
                "target_system": "billing",
                "payload": {
                    "system_key": "billing",
                    "name": "Billing System",
                    "base_url": "http://localhost:5091",
                },
                "require_approval": True,
            },
        )
        self.assertEqual(submit_res.status_code, 202)
        job_id = submit_res.json()["id"]
        self.assertEqual(submit_res.json()["status"], "AWAITING_APPROVAL")

        approve_res = self.client.post(
            f"/api/v1/admin/executions/{job_id}/approval",
            headers=self.admin_headers,
            json={"decision": "APPROVED", "comment": "Looks good"},
        )
        self.assertEqual(approve_res.status_code, 200)
        self.assertEqual(approve_res.json()["status"], "COMPLETED")

        # Verify system exists, then rollback
        systems = self.client.get("/api/v1/admin/systems", headers=self.admin_headers).json()["items"]
        self.assertTrue(any(s["system_key"] == "billing" for s in systems))

        rb_res = self.client.post(
            f"/api/v1/admin/executions/{job_id}/rollback", headers=self.admin_headers
        )
        self.assertEqual(rb_res.status_code, 200)
        self.assertEqual(rb_res.json()["status"], "ROLLED_BACK")

        systems_after = self.client.get("/api/v1/admin/systems", headers=self.admin_headers).json()["items"]
        self.assertFalse(any(s["system_key"] == "billing" for s in systems_after))

        # 2. Codegen preview via extend.py
        preview = self.client.post(
            "/api/v1/admin/codegen/preview?action=add-system&system_key=payroll",
            headers=self.admin_headers,
        )
        self.assertEqual(preview.status_code, 200)
        self.assertTrue(preview.json()["success"])
        self.assertIn("[DRY-RUN]", preview.json()["stdout"])

        # 3. Runtime config (non-secret only, never exposes raw secrets)
        cfg_res = self.client.get("/api/v1/admin/config", headers=self.admin_headers)
        self.assertEqual(cfg_res.status_code, 200)
        cfg_text = cfg_res.text
        self.assertNotIn("test-gemini-secret-do-not-expose", cfg_text)
        self.assertNotIn("test-dotnet-secret-do-not-expose", cfg_text)
        self.assertNotIn("test-static-jwt-secret-key-2026", cfg_text)

        upd_cfg = self.client.patch(
            "/api/v1/admin/config",
            headers=self.admin_headers,
            json={"vector_top_k": 8},
        )
        self.assertEqual(upd_cfg.status_code, 200)
        self.assertEqual(upd_cfg.json()["vector_top_k"], 8)

        # 4. Audit logs recorded
        audit_res = self.client.get("/api/v1/admin/audit/logs", headers=self.admin_headers)
        self.assertEqual(audit_res.status_code, 200)
        actions = {a["action"] for a in audit_res.json()["items"]}
        self.assertIn("command.approve", actions)
        self.assertIn("command.rollback", actions)
        self.assertIn("runtime_config.update", actions)

    def test_07_frontend_admin_button_hidden_and_admin_page_served(self):
        r_index = self.client.get("/")
        self.assertEqual(r_index.status_code, 200)
        self.assertIn('id="admin-dashboard-btn"', r_index.text)
        self.assertIn("hidden", r_index.text)

        r_admin = self.client.get("/admin")
        self.assertEqual(r_admin.status_code, 200)
        self.assertIn("Admin Platform", r_admin.text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
