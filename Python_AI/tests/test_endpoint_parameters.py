from __future__ import annotations

import ast
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from app.core.config import Settings
from app.core.exceptions import AppError
from app.infrastructure.codegen.generator import CodeGeneratorService
from app.infrastructure.database.platform_db import PlatformDatabase
from app.infrastructure.filesystem.backup_service import SystemBackupService
from app.infrastructure.filesystem.filesystem_service import SystemFilesystemService
from app.services.admin.audit_service import AuditService
from app.services.admin.endpoint_management_service import EndpointManagementService
from app.services.admin.parameter_validator import (
    parameters_to_prompt_schema,
    validate_and_split_parameters,
    validate_parameter_defs,
)
from app.services.admin.schemas import (
    EndpointCreateRequest,
    EndpointUpdateRequest,
    SystemCreateRequest,
)
from app.services.admin.system_registry_service import SystemRegistryService
from app.services.admin.system_scaffolding_service import SystemScaffoldingService


def _bootstrap_tmp(root: Path) -> None:
    repo_root = Path(__file__).resolve().parents[1]
    (root / "app" / "systems" / "base").mkdir(parents=True, exist_ok=True)
    (root / "app" / "services").mkdir(parents=True, exist_ok=True)
    (root / "app" / "api" / "v1").mkdir(parents=True, exist_ok=True)
    (root / "app" / "core").mkdir(parents=True, exist_ok=True)
    (root / "tests").mkdir(parents=True, exist_ok=True)
    src_dir = repo_root / ".agents" / "skills" / "extend-systems-and-endpoints" / "scripts"
    dst_dir = root / ".agents" / "skills" / "extend-systems-and-endpoints" / "scripts"
    dst_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src_dir / "extend.py", dst_dir / "extend.py")
    if (src_dir / "extend.cmd").is_file():
        shutil.copy2(src_dir / "extend.cmd", dst_dir / "extend.cmd")
    shutil.copy2(repo_root / "app" / "api" / "v1" / "router.py", root / "app" / "api" / "v1" / "router.py")
    shutil.copy2(repo_root / "app" / "core" / "app_container.py", root / "app" / "core" / "app_container.py")


class EndpointParametersTests(unittest.TestCase):
    def test_validate_coercion_defaults_and_stripping_all_8_types(self) -> None:
        defs = validate_parameter_defs(
            [
                {"name": "org_id", "type": "integer", "location": "path", "required": True},
                {"name": "from_date", "type": "date", "location": "query", "required": True},
                {"name": "updated_at", "type": "datetime", "location": "query", "required": False},
                {"name": "limit", "type": "integer", "location": "query", "required": False, "default": "25"},
                {"name": "min_total", "type": "number", "location": "query", "required": False},
                {"name": "active", "type": "boolean", "location": "query", "required": False},
                {"name": "note", "type": "string", "location": "body", "required": False},
                {"name": "tags", "type": "array", "location": "body", "required": False},
                {"name": "meta", "type": "object", "location": "body", "required": False},
            ],
            path="/orgs/{org_id}/sales",
        )
        split = validate_and_split_parameters(
            defs,
            raw_params={
                "org_id": "42",
                "from_date": "2026-01-01",
                "updated_at": "2026-01-02T10:30:00Z",
                "min_total": "99.5",
                "active": "true",
                "note": "ok",
                "tags": ["a", "b"],
                "meta": {"k": "v"},
                "unexpected_extra": "should_be_stripped",
            },
        )
        self.assertEqual(split["path"], {"org_id": 42})
        self.assertEqual(split["query"]["from_date"], "2026-01-01")
        self.assertEqual(split["query"]["limit"], 25)
        self.assertEqual(split["query"]["min_total"], 99.5)
        self.assertIs(split["query"]["active"], True)
        self.assertNotIn("unexpected_extra", split["query"])
        self.assertEqual(split["body"], {"note": "ok", "tags": ["a", "b"], "meta": {"k": "v"}})

    def test_missing_required_and_invalid_types_rejected(self) -> None:
        defs = validate_parameter_defs(
            [
                {"name": "count", "type": "integer", "location": "query", "required": True},
                {"name": "as_of", "type": "date", "location": "query", "required": True},
            ]
        )
        with self.assertRaises(AppError):
            validate_and_split_parameters(defs, raw_params={"count": "5"})
        with self.assertRaises(AppError):
            validate_and_split_parameters(defs, raw_params={"count": True, "as_of": "2026-01-01"})
        with self.assertRaises(AppError):
            validate_and_split_parameters(defs, raw_params={"count": 5, "as_of": "not-a-date"})

    def test_path_placeholder_mismatch_rejected(self) -> None:
        with self.assertRaises(AppError):
            validate_parameter_defs(
                [{"name": "item_id", "type": "integer", "location": "path", "required": True}],
                path="/items/all",
            )

    def test_prompt_catalog_supports_new_and_legacy_formats(self) -> None:
        legacy = parameters_to_prompt_schema({"from": "YYYY-MM-DD", "categoryId": "optional int"})
        self.assertEqual(legacy["from"]["type"], "date")
        self.assertTrue(legacy["from"]["required"])
        self.assertEqual(legacy["categoryId"]["type"], "integer")
        self.assertFalse(legacy["categoryId"]["required"])

    def test_cli_generates_typed_signatures_and_syncs_tool_schema(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _bootstrap_tmp(root)
            db = PlatformDatabase(":memory:")
            db.startup()
            settings = Settings(ssrf_allow_localhost=True)
            audit = AuditService(db)
            fs = SystemFilesystemService(project_root=root)
            backup = SystemBackupService(fs, backup_root=root / "storage" / "backups")
            codegen = CodeGeneratorService(project_root=root)
            scaffolding = SystemScaffoldingService(fs=fs, backup=backup, codegen=codegen, audit=audit)
            systems = SystemRegistryService(db, settings, audit, scaffolding=scaffolding)
            endpoints = EndpointManagementService(db, audit, scaffolding=scaffolding)

            try:
                sys_row = systems.create_system(
                    SystemCreateRequest(
                        system_key="param_sys",
                        name="Param Sys",
                        base_url="http://localhost:8095",
                    ),
                    actor_id="admin1",
                    actor_role="admin",
                )
                params = [
                    {"name": "start_date", "type": "date", "location": "query", "required": True, "description": "Start"},
                    {"name": "limit", "type": "integer", "location": "query", "required": False, "default": 10},
                ]
                ep = endpoints.create_endpoint(
                    sys_row["id"],
                    EndpointCreateRequest(
                        name="sales_report",
                        method="GET",
                        path="/sales-report",
                        parameters=params,
                        register_as_tool=True,
                    ),
                    actor_id="admin1",
                    actor_role="admin",
                )
                client_py = (root / "app" / "systems" / "param_sys" / "client.py").read_text(encoding="utf-8")
                routes_py = (root / "app" / "api" / "v1" / "param_sys_routes.py").read_text(encoding="utf-8")
                ast.parse(client_py)
                ast.parse(routes_py)
                self.assertIn("start_date: str,", client_py)
                self.assertIn("limit: int = 10,", client_py)
                self.assertIn("Query(...)", routes_py)

                # Tool schema synced on endpoint update
                updated_params = [
                    {"name": "start_date", "type": "date", "location": "query", "required": True},
                    {"name": "end_date", "type": "date", "location": "query", "required": False},
                ]
                endpoints.update_endpoint(
                    ep["id"],
                    EndpointUpdateRequest(parameters=updated_params, sync_filesystem=False),
                    actor_id="admin1",
                    actor_role="admin",
                )
                tool = db.fetch_one("SELECT input_schema_json FROM tool_registrations WHERE endpoint_id = ?", (ep["id"],))
                assert tool is not None
                saved = json.loads(tool["input_schema_json"])
                self.assertEqual([p["name"] for p in saved], ["start_date", "end_date"])

                # Adding parameters AFTER endpoint creation must update client.py, service.py, and routes.py
                ep2 = endpoints.create_endpoint(
                    sys_row["id"],
                    EndpointCreateRequest(
                        name="daily_totals",
                        method="GET",
                        path="/daily-totals",
                        parameters=[],
                    ),
                    actor_id="admin1",
                    actor_role="admin",
                )
                endpoints.update_endpoint(
                    ep2["id"],
                    EndpointUpdateRequest(
                        parameters=[
                            {"name": "target_date", "type": "date", "location": "query", "required": True},
                            {"name": "include_tax", "type": "boolean", "location": "query", "required": False, "default": True},
                        ],
                    ),
                    actor_id="admin1",
                    actor_role="admin",
                )
                c2 = (root / "app" / "systems" / "param_sys" / "client.py").read_text(encoding="utf-8")
                s2 = (root / "app" / "services" / "param_sys_service.py").read_text(encoding="utf-8")
                r2 = (root / "app" / "api" / "v1" / "param_sys_routes.py").read_text(encoding="utf-8")
                ast.parse(c2)
                ast.parse(s2)
                ast.parse(r2)
                self.assertIn("target_date: str,", c2)
                self.assertIn("include_tax: bool = True,", s2)
                self.assertIn("include_tax: bool = Query(default=True),", r2)
            finally:
                db.close()


if __name__ == "__main__":
    unittest.main()
