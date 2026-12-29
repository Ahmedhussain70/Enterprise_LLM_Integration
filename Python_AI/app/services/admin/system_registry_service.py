from __future__ import annotations

import os
from typing import Any

from app.core.config import Settings
from app.core.exceptions import AppError
from app.infrastructure.database.platform_db import PlatformDatabase, utc_now_iso
from app.infrastructure.security.ssrf import validate_external_url
from app.services.admin.audit_service import AuditService
from app.services.admin.schemas import SystemCreateRequest, SystemUpdateRequest
from app.services.admin.system_scaffolding_service import SystemScaffoldingService


class SystemRegistryService:
    """Manages registered external systems with dependency checks before deletion."""

    def __init__(
        self,
        db: PlatformDatabase,
        settings: Settings,
        audit: AuditService,
        scaffolding: SystemScaffoldingService | None = None,
    ) -> None:
        self._db = db
        self._settings = settings
        self._audit = audit
        self._scaffolding = scaffolding

    def _enrich_system(self, row: dict[str, Any]) -> dict[str, Any]:
        sys_id = int(row["id"])
        counts = self._db.fetch_one(
            """
            SELECT
                COUNT(*) AS registered_endpoints,
                SUM(CASE WHEN is_enabled = 1 THEN 1 ELSE 0 END) AS enabled_endpoints
            FROM endpoints
            WHERE system_id = ?
            """,
            (sys_id,),
        ) or {}
        tools = self._db.fetch_all(
            "SELECT id, tool_name, is_enabled FROM tool_registrations WHERE system_id = ? ORDER BY tool_name",
            (sys_id,),
        )
        auth_scheme = row.get("auth_scheme", "none")
        auth_env_var = row.get("auth_env_var", "")
        auth_configured = (
            auth_scheme == "none"
            or auth_scheme == "bearer_user"
            or (auth_scheme == "bearer_env" and bool(auth_env_var and os.environ.get(auth_env_var)))
        )
        return {
            **row,
            "is_builtin": bool(row["is_builtin"]),
            "is_enabled": bool(row["is_enabled"]),
            "registered_endpoints": int(counts.get("registered_endpoints") or 0),
            "enabled_endpoints": int(counts.get("enabled_endpoints") or 0),
            "associated_tools": tools,
            "auth_configured": auth_configured,
        }

    def list_systems(self) -> list[dict[str, Any]]:
        rows = self._db.fetch_all("SELECT * FROM systems ORDER BY is_builtin DESC, system_key ASC")
        return [self._enrich_system(r) for r in rows]

    def get_system_details(self, system_id: int) -> dict[str, Any]:
        row = self._db.fetch_one("SELECT * FROM systems WHERE id = ?", (system_id,))
        if not row:
            raise AppError("System not found.", status_code=404, error_code="system_not_found")
        endpoints = self._db.fetch_all(
            """
            SELECT e.*,
                   (SELECT COUNT(*) FROM tool_registrations t WHERE t.endpoint_id = e.id) AS tool_count
            FROM endpoints e
            WHERE e.system_id = ?
            ORDER BY e.path ASC, e.method ASC
            """,
            (system_id,),
        )
        history = self._db.fetch_all(
            """
            SELECT * FROM execution_jobs
            WHERE target_system = ?
            ORDER BY id DESC LIMIT 25
            """,
            (row["system_key"],),
        )
        return {
            "system": self._enrich_system(row),
            "endpoints": endpoints,
            "execution_history": history,
        }

    def create_system(
        self,
        req: SystemCreateRequest,
        *,
        actor_id: str,
        actor_role: str,
    ) -> dict[str, Any]:
        validate_external_url(
            req.base_url,
            allowed_domains=self._settings.allowed_external_domains,
            allow_localhost=self._settings.ssrf_allow_localhost,
        )
        if self._db.fetch_one("SELECT id FROM systems WHERE system_key = ?", (req.system_key,)):
            raise AppError(
                f"System '{req.system_key}' already exists.",
                status_code=409,
                error_code="system_exists",
            )

        fs_sync: dict[str, Any] | None = None
        if self._scaffolding is not None and req.sync_filesystem:
            fs_sync = self._scaffolding.create_system_files(
                req.system_key,
                name=req.name,
                description=req.description,
                base_url=req.base_url.rstrip("/"),
                auth_scheme=req.auth_scheme,
                auth_env_var=req.auth_env_var,
                actor_id=actor_id,
                actor_role=actor_role,
            )

        now = utc_now_iso()
        try:
            new_id = self._db.execute(
                """
                INSERT INTO systems (
                    system_key, name, description, base_url, auth_scheme, auth_env_var,
                    is_builtin, is_enabled, status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?)
                """,
                (
                    req.system_key,
                    req.name,
                    req.description,
                    req.base_url.rstrip("/"),
                    req.auth_scheme,
                    req.auth_env_var,
                    1 if req.is_enabled else 0,
                    "active" if req.is_enabled else "disabled",
                    now,
                    now,
                ),
            )
        except Exception:
            if fs_sync and fs_sync.get("generated") and self._scaffolding is not None:
                try:
                    self._scaffolding.delete_system_files(
                        req.system_key, actor_id=actor_id, actor_role=actor_role
                    )
                except Exception:
                    pass
            raise

        created = self._db.fetch_one("SELECT * FROM systems WHERE id = ?", (new_id,))
        assert created is not None
        self._audit.record_audit(
            actor_id=actor_id,
            actor_role=actor_role,
            action="system.create",
            resource_type="system",
            resource_id=str(new_id),
            after=created,
        )
        result = self._enrich_system(created)
        if fs_sync is not None:
            result["filesystem_sync"] = fs_sync
        return result

    def update_system(
        self,
        system_id: int,
        req: SystemUpdateRequest,
        *,
        actor_id: str,
        actor_role: str,
    ) -> dict[str, Any]:
        existing = self._db.fetch_one("SELECT * FROM systems WHERE id = ?", (system_id,))
        if not existing:
            raise AppError("System not found.", status_code=404, error_code="system_not_found")

        old_key = existing["system_key"]
        new_key = req.system_key if req.system_key is not None else old_key
        is_renaming = new_key != old_key
        if is_renaming:
            if existing["is_builtin"]:
                raise AppError(
                    "Built-in core systems cannot be renamed.",
                    status_code=400,
                    error_code="builtin_system_protected",
                )
            conflict = self._db.fetch_one(
                "SELECT id FROM systems WHERE system_key = ? AND id != ?", (new_key, system_id)
            )
            if conflict:
                raise AppError(
                    f"System key '{new_key}' is already registered.",
                    status_code=409,
                    error_code="system_key_exists",
                )

        base_url = existing["base_url"]
        if req.base_url is not None:
            validate_external_url(
                req.base_url,
                allowed_domains=self._settings.allowed_external_domains,
                allow_localhost=self._settings.ssrf_allow_localhost,
            )
            base_url = req.base_url.rstrip("/")

        new_name = req.name if req.name is not None else existing["name"]
        new_description = req.description if req.description is not None else existing["description"]
        fs_sync: dict[str, Any] | None = None

        if self._scaffolding is not None and req.sync_filesystem and not existing["is_builtin"]:
            if is_renaming:
                fs_sync = self._scaffolding.rename_system_files(
                    old_key, new_key, actor_id=actor_id, actor_role=actor_role
                )
            if req.name is not None or req.description is not None:
                meta_sync = self._scaffolding.update_system_metadata(
                    new_key,
                    name=new_name,
                    description=new_description,
                    actor_id=actor_id,
                    actor_role=actor_role,
                )
                fs_sync = {"rename": fs_sync, "metadata": meta_sync} if fs_sync else meta_sync

        is_enabled = existing["is_enabled"] if req.is_enabled is None else (1 if req.is_enabled else 0)
        status = "active" if is_enabled else "disabled"
        now = utc_now_iso()
        try:
            self._db.execute_update(
                """
                UPDATE systems
                SET system_key = ?, name = ?, description = ?, base_url = ?, auth_scheme = ?,
                    auth_env_var = ?, is_enabled = ?, status = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    new_key,
                    new_name,
                    new_description,
                    base_url,
                    req.auth_scheme if req.auth_scheme is not None else existing["auth_scheme"],
                    req.auth_env_var if req.auth_env_var is not None else existing["auth_env_var"],
                    is_enabled,
                    status,
                    now,
                    system_id,
                ),
            )
        except Exception:
            if is_renaming and self._scaffolding is not None and req.sync_filesystem and not existing["is_builtin"]:
                try:
                    self._scaffolding.rename_system_files(
                        new_key, old_key, actor_id=actor_id, actor_role=actor_role
                    )
                except Exception:
                    pass
            raise
        updated = self._db.fetch_one("SELECT * FROM systems WHERE id = ?", (system_id,))
        assert updated is not None
        self._audit.record_audit(
            actor_id=actor_id,
            actor_role=actor_role,
            action="system.rename" if is_renaming else "system.update",
            resource_type="system",
            resource_id=str(system_id),
            before=existing,
            after=updated,
        )
        result = self._enrich_system(updated)
        if fs_sync is not None:
            result["filesystem_sync"] = fs_sync
        return result

    def check_dependencies(self, system_id: int) -> dict[str, Any]:
        row = self._db.fetch_one("SELECT * FROM systems WHERE id = ?", (system_id,))
        if not row:
            raise AppError("System not found.", status_code=404, error_code="system_not_found")
        endpoints = self._db.fetch_all(
            "SELECT id, name, method, path FROM endpoints WHERE system_id = ?", (system_id,)
        )
        tools = self._db.fetch_all(
            "SELECT id, tool_name FROM tool_registrations WHERE system_id = ?", (system_id,)
        )
        skills = self._db.fetch_all(
            "SELECT id, skill_key, name FROM skills WHERE system_id = ?", (system_id,)
        )
        has_deps = bool(endpoints or tools or skills)
        return {
            "system_id": system_id,
            "system_key": row["system_key"],
            "is_builtin": bool(row["is_builtin"]),
            "can_delete": (not bool(row["is_builtin"])) and (not has_deps),
            "dependencies": {
                "endpoints": endpoints,
                "tools": tools,
                "skills": skills,
            },
        }

    def preview_system_removal(self, system_id: int) -> dict[str, Any]:
        dep_report = self.check_dependencies(system_id)
        row = self._db.fetch_one("SELECT * FROM systems WHERE id = ?", (system_id,))
        assert row is not None
        cli_preview: dict[str, Any] | None = None
        if self._scaffolding is not None and not row["is_builtin"]:
            cli_preview = self._scaffolding.preview_remove_system(row["system_key"])
        return {
            **dep_report,
            "is_builtin": bool(row["is_builtin"]),
            "cli_preview": cli_preview,
        }

    def delete_system(
        self,
        system_id: int,
        *,
        confirm_cascade: bool = False,
        actor_id: str,
        actor_role: str,
    ) -> dict[str, Any]:
        dep_report = self.check_dependencies(system_id)
        if dep_report["is_builtin"]:
            raise AppError(
                "Built-in core systems cannot be deleted from the dashboard.",
                status_code=400,
                error_code="builtin_system_protected",
            )
        deps = dep_report["dependencies"]
        has_deps = any(deps[k] for k in ("endpoints", "tools", "skills"))
        if has_deps and not confirm_cascade:
            raise AppError(
                "System has dependent endpoints, tools, or skills. Confirm dependency removal first.",
                status_code=409,
                error_code="system_has_dependencies",
                details=deps,
            )
        existing = self._db.fetch_one("SELECT * FROM systems WHERE id = ?", (system_id,))
        assert existing is not None
        fs_sync: dict[str, Any] | None = None
        if self._scaffolding is not None and not existing["is_builtin"]:
            fs_sync = self._scaffolding.delete_system_files(
                existing["system_key"], actor_id=actor_id, actor_role=actor_role
            )
        self._db.execute_update("DELETE FROM systems WHERE id = ?", (system_id,))
        self._audit.record_audit(
            actor_id=actor_id,
            actor_role=actor_role,
            action="system.delete",
            resource_type="system",
            resource_id=str(system_id),
            before=existing,
            after={"deleted": True, "cascade_confirmed": confirm_cascade, "filesystem_sync": fs_sync},
        )
        result: dict[str, Any] = {
            "deleted": True,
            "system_id": system_id,
            "dependencies_removed": deps,
        }
        if fs_sync is not None:
            result["filesystem_sync"] = fs_sync
        return result
