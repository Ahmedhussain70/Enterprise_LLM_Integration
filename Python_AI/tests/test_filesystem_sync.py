from __future__ import annotations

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
from app.services.admin.schemas import (
    EndpointCreateRequest,
    EndpointUpdateRequest,
    SystemCreateRequest,
    SystemUpdateRequest,
)
from app.services.admin.system_registry_service import SystemRegistryService
from app.services.admin.system_scaffolding_service import SystemScaffoldingService


def _seed_fake_project(root: Path, system_key: str = "payroll") -> None:
    """Create a realistic isolated system slice + router + container inside tmp root."""
    sys_dir = root / "app" / "systems" / system_key
    sys_dir.mkdir(parents=True, exist_ok=True)
    (root / "app" / "systems" / "base").mkdir(parents=True, exist_ok=True)
    (root / "app" / "services").mkdir(parents=True, exist_ok=True)
    (root / "app" / "api" / "v1").mkdir(parents=True, exist_ok=True)
    (root / "app" / "core").mkdir(parents=True, exist_ok=True)
    (root / "tests").mkdir(parents=True, exist_ok=True)

    # Copy real extend.py script so CodeGeneratorService executes in isolated tmp root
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

    # Another unrelated system that must never be touched
    other_dir = root / "app" / "systems" / "accounting"
    other_dir.mkdir(parents=True, exist_ok=True)
    (other_dir / "client.py").write_text("class AccountingClient:\n    pass\n", encoding="utf-8")

    # Target system files
    (sys_dir / "__init__.py").write_text(
        f'"""Payroll system package."""\nfrom app.systems.{system_key}.client import PayrollClient\n',
        encoding="utf-8",
    )
    (sys_dir / "endpoints.py").write_text(
        f'BASE = "/api/{system_key}"\n'
        f'CUSTOM_KEEP = f"{{BASE}}/custom-keep"\n'
        f'GET_RUNS = f"{{BASE}}/runs"\n',
        encoding="utf-8",
    )
    (sys_dir / "schemas.py").write_text(
        "from app.systems.base.schemas import DotNetModel\n",
        encoding="utf-8",
    )
    (sys_dir / "exceptions.py").write_text(
        f'class PayrollError(Exception):\n    system_name = "{system_key}"\n',
        encoding="utf-8",
    )
    (sys_dir / "client.py").write_text(
        f"from app.systems.{system_key} import endpoints\n"
        "class PayrollClient:\n"
        "    async def get_custom_keep(self, access_token: str | None = None):\n"
        "        # CUSTOM BUSINESS LOGIC MUST STAY\n"
        "        return await self._get(endpoints.CUSTOM_KEEP, access_token=access_token)\n\n"
        "    async def get_runs(self, access_token: str | None = None):\n"
        "        return await self._get(endpoints.GET_RUNS, access_token=access_token)\n",
        encoding="utf-8",
    )
    (root / "app" / "services" / f"{system_key}_service.py").write_text(
        f"from app.systems.{system_key}.client import PayrollClient\n"
        "class PayrollService:\n"
        "    def __init__(self, client: PayrollClient) -> None:\n"
        "        self._client = client\n\n"
        "    async def get_custom_keep(self, access_token: str | None = None):\n"
        "        return await self._client.get_custom_keep(access_token=access_token)\n\n"
        "    async def get_runs(self, access_token: str | None = None):\n"
        "        return await self._client.get_runs(access_token=access_token)\n",
        encoding="utf-8",
    )
    (root / "app" / "api" / "v1" / f"{system_key}_routes.py").write_text(
        f"from fastapi import APIRouter, Depends\n"
        f"from app.core.app_container import get_{system_key}_service\n"
        f"router = APIRouter()\n\n"
        f'@router.get("/custom-keep")\n'
        f"async def get_custom_keep(svc=Depends(get_{system_key}_service)):\n"
        f"    return await svc.get_custom_keep()\n\n"
        f'@router.get("/runs")\n'
        f"async def get_runs(svc=Depends(get_{system_key}_service)):\n"
        f"    return await svc.get_runs()\n",
        encoding="utf-8",
    )
    (root / "tests" / f"test_system_{system_key}.py").write_text(
        f"import app.systems.{system_key}\n",
        encoding="utf-8",
    )
    (root / "app" / "api" / "v1" / "router.py").write_text(
        "from fastapi import APIRouter\n"
        "from app.api.v1.accounting_routes import router as accounting_router\n"
        f"from app.api.v1.{system_key}_routes import router as {system_key}_router\n\n"
        "v1_router = APIRouter()\n"
        'v1_router.include_router(accounting_router, prefix="/accounting", tags=["Accounting"])\n'
        f'v1_router.include_router({system_key}_router, prefix="/{system_key}", tags=["Payroll"])\n',
        encoding="utf-8",
    )
    (root / "app" / "core" / "app_container.py").write_text(
        f"from app.services.{system_key}_service import PayrollService\n"
        f"from app.systems.{system_key}.client import PayrollClient\n\n"
        "class AppContainer:\n"
        f"    {system_key}_client: PayrollClient\n"
        f"    {system_key}_service: PayrollService\n\n"
        "def build_container():\n"
        f"    {system_key}_client = PayrollClient(http_client)\n"
        f"    {system_key}_service = PayrollService({system_key}_client)\n"
        f"    return AppContainer({system_key}_client={system_key}_client, {system_key}_service={system_key}_service)\n\n"
        f"def get_{system_key}_service(request):\n"
        f"    return request.app.state.container.{system_key}_service\n",
        encoding="utf-8",
    )


class FilesystemSyncTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        _seed_fake_project(self.root, "payroll")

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

    def test_path_traversal_and_invalid_keys_rejected(self) -> None:
        for bad_key in ("../etc", "a/b", "Accounting!", "123bad", ""):
            with self.assertRaises(AppError):
                self.fs.validate_system_key(bad_key)

    def test_edit_metadata_and_rename_system_syncs_db_and_files(self) -> None:
        created = self.systems.create_system(
            SystemCreateRequest(
                system_key="payroll",
                name="Payroll",
                description="Initial payroll",
                base_url="http://localhost:8000",
                sync_filesystem=False,
            ),
            actor_id="admin1",
            actor_role="admin",
        )
        updated = self.systems.update_system(
            created["id"],
            SystemUpdateRequest(
                system_key="payroll_v2",
                name="Payroll V2",
                description="Updated payroll description",
            ),
            actor_id="admin1",
            actor_role="admin",
        )
        self.assertEqual(updated["system_key"], "payroll_v2")
        self.assertEqual(updated["name"], "Payroll V2")
        self.assertFalse((self.root / "app" / "systems" / "payroll").exists())
        self.assertTrue((self.root / "app" / "systems" / "payroll_v2" / "client.py").exists())
        self.assertTrue((self.root / "app" / "services" / "payroll_v2_service.py").exists())
        self.assertTrue((self.root / "app" / "api" / "v1" / "payroll_v2_routes.py").exists())

        router_text = (self.root / "app" / "api" / "v1" / "router.py").read_text(encoding="utf-8")
        self.assertIn("payroll_v2_routes", router_text)
        self.assertNotIn("payroll_routes", router_text)
        self.assertIn("accounting_routes", router_text)

        container_text = (self.root / "app" / "core" / "app_container.py").read_text(encoding="utf-8")
        self.assertIn("payroll_v2_service", container_text)
        self.assertNotIn("get_payroll_service", container_text)

    def test_endpoint_edit_and_delete_preserve_unrelated_custom_code(self) -> None:
        sys_row = self.systems.create_system(
            SystemCreateRequest(
                system_key="payroll",
                name="Payroll",
                base_url="http://localhost:8000",
                sync_filesystem=False,
            ),
            actor_id="admin1",
            actor_role="admin",
        )
        ep = self.endpoints.create_endpoint(
            sys_row["id"],
            EndpointCreateRequest(
                name="runs",
                method="GET",
                path="/api/payroll/runs",
                sync_filesystem=False,
            ),
            actor_id="admin1",
            actor_role="admin",
        )

        # Edit endpoint name/path
        self.endpoints.update_endpoint(
            ep["id"],
            EndpointUpdateRequest(
                name="pay_runs",
                method="GET",
                path="/api/payroll/pay-runs",
            ),
            actor_id="admin1",
            actor_role="admin",
        )
        ep_file = (self.root / "app" / "systems" / "payroll" / "endpoints.py").read_text(encoding="utf-8")
        client_file = (self.root / "app" / "systems" / "payroll" / "client.py").read_text(encoding="utf-8")
        self.assertIn("CUSTOM_KEEP", ep_file)
        self.assertIn("CUSTOM BUSINESS LOGIC MUST STAY", client_file)
        self.assertIn("/pay-runs", ep_file)

        # Delete edited endpoint while preserving custom_keep
        self.endpoints.delete_endpoint(
            ep["id"],
            confirm_cascade=True,
            actor_id="admin1",
            actor_role="admin",
        )
        client_after = (self.root / "app" / "systems" / "payroll" / "client.py").read_text(encoding="utf-8")
        self.assertIn("CUSTOM BUSINESS LOGIC MUST STAY", client_after)
        self.assertNotIn("def get_pay_runs", client_after)

    def test_delete_system_cleans_up_without_affecting_other_systems(self) -> None:
        sys_row = self.systems.create_system(
            SystemCreateRequest(
                system_key="payroll",
                name="Payroll",
                base_url="http://localhost:8000",
                sync_filesystem=False,
            ),
            actor_id="admin1",
            actor_role="admin",
        )
        self.systems.delete_system(
            sys_row["id"],
            confirm_cascade=True,
            actor_id="admin1",
            actor_role="admin",
        )
        self.assertFalse((self.root / "app" / "systems" / "payroll").exists())
        self.assertFalse((self.root / "app" / "services" / "payroll_service.py").exists())
        self.assertFalse((self.root / "app" / "api" / "v1" / "payroll_routes.py").exists())
        self.assertFalse((self.root / "tests" / "test_system_payroll.py").exists())
        # Unrelated system untouched
        self.assertTrue((self.root / "app" / "systems" / "accounting" / "client.py").exists())
        router_text = (self.root / "app" / "api" / "v1" / "router.py").read_text(encoding="utf-8")
        self.assertNotIn("payroll_routes", router_text)
        self.assertIn("accounting_routes", router_text)

    def test_backup_rollback_restores_original_files_on_failure(self) -> None:
        target = self.root / "app" / "systems" / "payroll" / "endpoints.py"
        original = target.read_text(encoding="utf-8")

        def boom():
            target.write_text("# corrupted\n", encoding="utf-8")
            raise RuntimeError("simulated crash")

        with self.assertRaises(AppError):
            self.scaffolding._with_backup_and_rollback(
                "test_fail",
                [target],
                boom,
                actor_id="admin1",
                actor_role="admin",
                audit_action="system.update",
                resource_id="payroll",
            )
        self.assertEqual(target.read_text(encoding="utf-8"), original)


if __name__ == "__main__":
    unittest.main()
