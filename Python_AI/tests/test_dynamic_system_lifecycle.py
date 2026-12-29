from __future__ import annotations

import ast
import asyncio
import importlib.util
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock

from fastapi import APIRouter, FastAPI

from app.api.v1.dynamic_loader import (
    discover_and_mount_dynamic_routers,
    is_system_router_registered,
    register_system_router_on_app,
)
from app.core.config import Settings
from app.core.exceptions import AppError
from app.infrastructure.codegen.generator import CodeGeneratorService
from app.infrastructure.database.platform_db import PlatformDatabase
from app.infrastructure.filesystem.backup_service import SystemBackupService
from app.infrastructure.filesystem.filesystem_service import SystemFilesystemService
from app.services.admin.audit_service import AuditService
from app.services.admin.endpoint_management_service import EndpointManagementService
from app.services.admin.schemas import EndpointCreateRequest, SystemCreateRequest
from app.services.admin.system_registry_service import SystemRegistryService
from app.services.admin.system_scaffolding_service import SystemScaffoldingService


def _bootstrap_tmp_project(root: Path) -> None:
    """Create minimal workspace skeleton with the exact markers expected by extend.py."""
    (root / "app" / "systems" / "base").mkdir(parents=True, exist_ok=True)
    (root / "app" / "services").mkdir(parents=True, exist_ok=True)
    (root / "app" / "api" / "v1").mkdir(parents=True, exist_ok=True)
    (root / "app" / "core").mkdir(parents=True, exist_ok=True)
    (root / "tests").mkdir(parents=True, exist_ok=True)

    # Copy real extend.py script into tmp root
    src_dir = (
        Path(__file__).resolve().parents[1]
        / ".agents"
        / "skills"
        / "extend-systems-and-endpoints"
        / "scripts"
    )
    dst_dir = root / ".agents" / "skills" / "extend-systems-and-endpoints" / "scripts"
    dst_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src_dir / "extend.py", dst_dir / "extend.py")
    if (src_dir / "extend.cmd").is_file():
        shutil.copy2(src_dir / "extend.cmd", dst_dir / "extend.cmd")

    # Copy real router.py, app_container.py, and extend.py so scaffolding runs identically to production
    repo_root = Path(__file__).resolve().parents[1]
    shutil.copy2(repo_root / "app" / "api" / "v1" / "router.py", root / "app" / "api" / "v1" / "router.py")
    shutil.copy2(repo_root / "app" / "core" / "app_container.py", root / "app" / "core" / "app_container.py")


class DynamicSystemLifecycleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        _bootstrap_tmp_project(self.root)

        self.db = PlatformDatabase(":memory:")
        self.db.startup()
        self.settings = Settings(ssrf_allow_localhost=True)
        self.audit = AuditService(self.db)
        self.fs = SystemFilesystemService(project_root=self.root)
        self.backup = SystemBackupService(self.fs, backup_root=self.root / "storage" / "backups")
        self.codegen = CodeGeneratorService(project_root=self.root)
        self.scaffolding = SystemScaffoldingService(
            fs=self.fs,
            backup=self.backup,
            codegen=self.codegen,
            audit=self.audit,
        )
        self.systems = SystemRegistryService(
            self.db, self.settings, self.audit, scaffolding=self.scaffolding
        )
        self.endpoints = EndpointManagementService(
            self.db, self.audit, scaffolding=self.scaffolding
        )

    def tearDown(self) -> None:
        self.db.close()
        self.tmp.cleanup()

    def test_1_create_system_generates_files_config_and_db_record(self) -> None:
        created = self.systems.create_system(
            SystemCreateRequest(
                system_key="billing_dyn",
                name="Billing Dynamic",
                description="Billing integration",
                base_url="http://localhost:8090",
                auth_scheme="bearer_env",
                auth_env_var="BILLING_API_TOKEN",
            ),
            actor_id="admin1",
            actor_role="admin",
        )
        self.assertEqual(created["system_key"], "billing_dyn")
        self.assertTrue(created["filesystem_sync"]["generated"])

        sys_dir = self.root / "app" / "systems" / "billing_dyn"
        for expected in (
            "__init__.py",
            "client.py",
            "endpoints.py",
            "schemas.py",
            "exceptions.py",
        ):
            fp = sys_dir / expected
            self.assertTrue(fp.is_file(), f"Missing {expected}")
            ast.parse(fp.read_text(encoding="utf-8"), filename=str(fp))

        self.assertTrue((self.root / "app" / "services" / "billing_dyn_service.py").is_file())
        self.assertTrue((self.root / "app" / "api" / "v1" / "billing_dyn_routes.py").is_file())
        self.assertTrue((self.root / "tests" / "test_system_billing_dyn.py").is_file())
        self.assertFalse((sys_dir / "config.py").exists())
        self.assertFalse((sys_dir / "endpoints").exists())

        # Dry-run removal must preview without deleting any file
        preview = self.systems.preview_system_removal(created["id"])
        self.assertTrue(preview["cli_preview"]["success"])
        self.assertIn("DRY-RUN", preview["cli_preview"]["stdout"])
        self.assertTrue(sys_dir.exists())

    def test_2_create_endpoint_updates_cli_slice(self) -> None:
        sys_row = self.systems.create_system(
            SystemCreateRequest(
                system_key="sales_dyn",
                name="Sales Dynamic",
                base_url="http://localhost:8091",
            ),
            actor_id="admin1",
            actor_role="admin",
        )
        ep = self.endpoints.create_endpoint(
            sys_row["id"],
            EndpointCreateRequest(
                name="get_sales",
                method="GET",
                path="/sales",
                description="Retrieve sales information.",
                parameters={"start_date": "string", "end_date": "string"},
            ),
            actor_id="admin1",
            actor_role="admin",
        )
        self.assertTrue(ep["filesystem_sync"]["generated"])
        ep_file = self.root / "app" / "systems" / "sales_dyn" / "endpoints.py"
        routes_file = self.root / "app" / "api" / "v1" / "sales_dyn_routes.py"
        self.assertIn("GET_SALES", ep_file.read_text(encoding="utf-8"))
        self.assertIn("/sales", routes_file.read_text(encoding="utf-8"))
        self.assertFalse((self.root / "app" / "systems" / "sales_dyn" / "endpoints").exists())

    def test_3_multiple_systems_are_independent(self) -> None:
        self.systems.create_system(
            SystemCreateRequest(
                system_key="acct_dyn",
                name="Accounting Dyn",
                base_url="http://localhost:8092",
            ),
            actor_id="admin1",
            actor_role="admin",
        )
        self.systems.create_system(
            SystemCreateRequest(
                system_key="inv_dyn",
                name="Inventory Dyn",
                base_url="http://localhost:8093",
            ),
            actor_id="admin1",
            actor_role="admin",
        )
        self.assertTrue((self.root / "app" / "systems" / "acct_dyn" / "client.py").is_file())
        self.assertTrue((self.root / "app" / "systems" / "inv_dyn" / "client.py").is_file())
        self.assertTrue((self.root / "app" / "api" / "v1" / "acct_dyn_routes.py").is_file())
        self.assertTrue((self.root / "app" / "api" / "v1" / "inv_dyn_routes.py").is_file())

    def test_4_dynamic_router_discovery_survives_restart_and_skips_broken(self) -> None:
        api_dir = self.root / "app" / "api" / "v1"
        (api_dir / "alpha_routes.py").write_text(
            "from fastapi import APIRouter\n"
            "router = APIRouter()\n"
            '@router.get("/ping")\n'
            "async def ping():\n"
            '    return {"ok": True}\n',
            encoding="utf-8",
        )
        (api_dir / "broken_routes.py").write_text(
            "def syntax error here ???\n",
            encoding="utf-8",
        )
        v1 = APIRouter()
        status = discover_and_mount_dynamic_routers(v1, api_v1_dir=api_dir)
        self.assertIn("alpha", status["loaded"])
        self.assertIn("broken", status["failed"])

        # Mounting again must not duplicate routes
        status2 = discover_and_mount_dynamic_routers(v1, api_v1_dir=api_dir)
        self.assertNotIn("alpha", status2["loaded"])

        # Live runtime registration on a FastAPI app
        app = FastAPI()
        res = register_system_router_on_app(app, "alpha", api_v1_dir=api_dir)
        self.assertTrue(res["registered"])
        self.assertEqual(res["routes_added"], 1)
        self.assertTrue(is_system_router_registered(app, "alpha"))

    def test_5_failure_handling_invalid_and_duplicate_routes(self) -> None:
        sys_row = self.systems.create_system(
            SystemCreateRequest(
                system_key="ops_dyn",
                name="Ops Dyn",
                base_url="http://localhost:8094",
            ),
            actor_id="admin1",
            actor_role="admin",
        )
        with self.assertRaises(AppError):
            self.endpoints.create_endpoint(
                sys_row["id"],
                EndpointCreateRequest(
                    name="bad_path",
                    method="GET",
                    path="no-leading-slash",
                ),
                actor_id="admin1",
                actor_role="admin",
            )
        self.assertEqual(self.endpoints.list_by_system(sys_row["id"]), [])

        self.endpoints.create_endpoint(
            sys_row["id"],
            EndpointCreateRequest(
                name="health",
                method="GET",
                path="/health",
            ),
            actor_id="admin1",
            actor_role="admin",
        )
        with self.assertRaises(AppError) as ctx:
            self.endpoints.create_endpoint(
                sys_row["id"],
                EndpointCreateRequest(
                    name="health_dup",
                    method="GET",
                    path="/health",
                ),
                actor_id="admin1",
                actor_role="admin",
            )
        self.assertEqual(ctx.exception.status_code, 409)
        self.assertEqual(len(self.endpoints.list_by_system(sys_row["id"])), 1)


if __name__ == "__main__":
    unittest.main()
