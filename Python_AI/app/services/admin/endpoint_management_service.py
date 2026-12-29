from __future__ import annotations

import json
from typing import Any

from app.core.exceptions import AppError
from app.infrastructure.database.platform_db import PlatformDatabase, utc_now_iso
from app.infrastructure.http.client import validate_api_path
from app.services.admin.audit_service import AuditService
from app.services.admin.parameter_validator import (
    normalize_parameter_defs,
    validate_parameter_defs,
)
from app.services.admin.schemas import EndpointCreateRequest, EndpointUpdateRequest
from app.services.admin.system_scaffolding_service import SystemScaffoldingService


class EndpointManagementService:
    """Manages API endpoints per system with schema and dependency validation."""

    def __init__(
        self,
        db: PlatformDatabase,
        audit: AuditService,
        scaffolding: SystemScaffoldingService | None = None,
    ) -> None:
        self._db = db
        self._audit = audit
        self._scaffolding = scaffolding

    def list_by_system(self, system_id: int) -> list[dict[str, Any]]:
        if not self._db.fetch_one("SELECT id FROM systems WHERE id = ?", (system_id,)):
            raise AppError("System not found.", status_code=404, error_code="system_not_found")
        return self._db.fetch_all(
            """
            SELECT e.*,
                   (SELECT COUNT(*) FROM tool_registrations t WHERE t.endpoint_id = e.id) AS tool_count
            FROM endpoints e
            WHERE e.system_id = ?
            ORDER BY e.path ASC, e.method ASC
            """,
            (system_id,),
        )

    def get_endpoint(self, endpoint_id: int) -> dict[str, Any]:
        row = self._db.fetch_one("SELECT * FROM endpoints WHERE id = ?", (endpoint_id,))
        if not row:
            raise AppError("Endpoint not found.", status_code=404, error_code="endpoint_not_found")
        return row

    def create_endpoint(
        self,
        system_id: int,
        req: EndpointCreateRequest,
        *,
        actor_id: str,
        actor_role: str,
    ) -> dict[str, Any]:
        system = self._db.fetch_one("SELECT * FROM systems WHERE id = ?", (system_id,))
        if not system:
            raise AppError("Target system not found.", status_code=404, error_code="system_not_found")

        try:
            validate_api_path(req.path)
        except ValueError as exc:
            raise AppError(str(exc), status_code=400, error_code="invalid_endpoint_path") from exc

        dup = self._db.fetch_one(
            "SELECT id FROM endpoints WHERE system_id = ? AND ((method = ? AND path = ?) OR name = ?)",
            (system_id, req.method, req.path, req.name),
        )
        if dup:
            raise AppError(
                "An endpoint with the same name or method+path already exists in this system.",
                status_code=409,
                error_code="endpoint_conflict",
            )

        normalized_params = (
            validate_parameter_defs(req.parameters, path=req.path)
            if isinstance(req.parameters, list)
            else req.parameters
        )

        fs_sync: dict[str, Any] | None = None
        if self._scaffolding is not None and req.sync_filesystem and not system["is_builtin"]:
            fs_sync = self._scaffolding.add_endpoint_files(
                system["system_key"],
                endpoint_name=req.name,
                path=req.path,
                method=req.method,
                description=req.description,
                timeout_seconds=float(req.timeout_seconds),
                auth_required=bool(req.auth_required),
                parameters=normalized_params,
                actor_id=actor_id,
                actor_role=actor_role,
            )

        now = utc_now_iso()
        try:
            ep_id = self._db.execute(
                """
                INSERT INTO endpoints (
                    system_id, name, method, path, description,
                    parameters_json, request_schema_json, response_schema_json,
                    auth_required, timeout_seconds, is_enabled, is_builtin,
                    delete_permitted, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)
                """,
                (
                    system_id,
                    req.name,
                    req.method,
                    req.path,
                    req.description,
                    json.dumps(normalized_params, ensure_ascii=False),
                    json.dumps(req.request_schema, ensure_ascii=False),
                    json.dumps(req.response_schema, ensure_ascii=False),
                    1 if req.auth_required else 0,
                    float(req.timeout_seconds),
                    1 if req.is_enabled else 0,
                    1 if req.delete_permitted else 0,
                    now,
                    now,
                ),
            )
        except Exception:
            if fs_sync and fs_sync.get("generated") and self._scaffolding is not None:
                try:
                    self._scaffolding.delete_endpoint_files(
                        system["system_key"],
                        endpoint_name=req.name,
                        method=req.method,
                        path=req.path,
                        actor_id=actor_id,
                        actor_role=actor_role,
                    )
                except Exception:
                    pass
            raise

        if req.register_as_tool:
            t_name = (req.tool_name or f"{system['system_key']}_{req.name}").strip().lower()
            if self._db.fetch_one("SELECT id FROM tool_registrations WHERE tool_name = ?", (t_name,)):
                if fs_sync and fs_sync.get("generated") and self._scaffolding is not None:
                    try:
                        self._scaffolding.delete_endpoint_files(
                            system["system_key"],
                            endpoint_name=req.name,
                            method=req.method,
                            path=req.path,
                            actor_id=actor_id,
                            actor_role=actor_role,
                        )
                    except Exception:
                        pass
                self._db.execute_update("DELETE FROM endpoints WHERE id = ?", (ep_id,))
                raise AppError(
                    f"Tool '{t_name}' is already registered.",
                    status_code=409,
                    error_code="tool_exists",
                )
            self._db.execute(
                """
                INSERT INTO tool_registrations (
                    tool_name, system_id, endpoint_id, description,
                    input_schema_json, allowed_roles_json, is_enabled, is_builtin,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, 1, 0, ?, ?)
                """,
                (
                    t_name,
                    system_id,
                    ep_id,
                    req.tool_description or req.description or t_name,
                    json.dumps(normalized_params, ensure_ascii=False),
                    json.dumps(["admin", "user"]),
                    now,
                    now,
                ),
            )

        created = self.get_endpoint(ep_id)
        self._audit.record_audit(
            actor_id=actor_id,
            actor_role=actor_role,
            action="endpoint.create",
            resource_type="endpoint",
            resource_id=str(ep_id),
            after=created,
        )
        if fs_sync is not None:
            created["filesystem_sync"] = fs_sync
        return created

    def update_endpoint(
        self,
        endpoint_id: int,
        req: EndpointUpdateRequest,
        *,
        actor_id: str,
        actor_role: str,
    ) -> dict[str, Any]:
        existing = self.get_endpoint(endpoint_id)
        new_path = req.path if req.path is not None else existing["path"]
        try:
            validate_api_path(new_path)
        except ValueError as exc:
            raise AppError(str(exc), status_code=400, error_code="invalid_endpoint_path") from exc

        now = utc_now_iso()
        new_name = req.name if req.name is not None else existing["name"]
        new_method = req.method if req.method is not None else existing["method"]

        updated_params_json = existing["parameters_json"]
        validated_params_list: list[dict[str, Any]] | None = None
        if req.parameters is not None:
            validated_params = (
                validate_parameter_defs(req.parameters, path=new_path)
                if isinstance(req.parameters, list)
                else req.parameters
            )
            if isinstance(validated_params, list):
                validated_params_list = validated_params
            updated_params_json = json.dumps(validated_params, ensure_ascii=False)

        fs_sync: dict[str, Any] | None = None
        if self._scaffolding is not None and req.sync_filesystem:
            sys_row = self._db.fetch_one(
                "SELECT system_key, is_builtin FROM systems WHERE id = ?", (existing["system_id"],)
            )
            if sys_row and not sys_row["is_builtin"]:
                fs_sync = self._scaffolding.update_endpoint_files(
                    sys_row["system_key"],
                    old_name=existing["name"],
                    old_method=existing["method"],
                    old_path=existing["path"],
                    new_name=new_name,
                    new_method=new_method,
                    new_path=new_path,
                    parameters=validated_params_list,
                    actor_id=actor_id,
                    actor_role=actor_role,
                )

        self._db.execute_update(
            """
            UPDATE endpoints
            SET name = ?, method = ?, path = ?, description = ?,
                parameters_json = ?, request_schema_json = ?, response_schema_json = ?,
                auth_required = ?, timeout_seconds = ?, is_enabled = ?,
                delete_permitted = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                new_name,
                new_method,
                new_path,
                req.description if req.description is not None else existing["description"],
                updated_params_json,
                json.dumps(req.request_schema, ensure_ascii=False)
                if req.request_schema is not None
                else existing["request_schema_json"],
                json.dumps(req.response_schema, ensure_ascii=False)
                if req.response_schema is not None
                else existing["response_schema_json"],
                (1 if req.auth_required else 0)
                if req.auth_required is not None
                else existing["auth_required"],
                float(req.timeout_seconds)
                if req.timeout_seconds is not None
                else existing["timeout_seconds"],
                (1 if req.is_enabled else 0)
                if req.is_enabled is not None
                else existing["is_enabled"],
                (1 if req.delete_permitted else 0)
                if req.delete_permitted is not None
                else existing["delete_permitted"],
                now,
                endpoint_id,
            ),
        )
        if req.parameters is not None:
            # Keep associated AI tool registrations synchronized with endpoint parameter defs
            self._db.execute_update(
                "UPDATE tool_registrations SET input_schema_json = ?, updated_at = ? WHERE endpoint_id = ?",
                (updated_params_json, now, endpoint_id),
            )
        updated = self.get_endpoint(endpoint_id)
        self._audit.record_audit(
            actor_id=actor_id,
            actor_role=actor_role,
            action="endpoint.update",
            resource_type="endpoint",
            resource_id=str(endpoint_id),
            before=existing,
            after=updated,
        )
        if fs_sync is not None:
            updated["filesystem_sync"] = fs_sync
        return updated

    def check_dependencies(self, endpoint_id: int) -> dict[str, Any]:
        ep = self.get_endpoint(endpoint_id)
        tools = self._db.fetch_all(
            "SELECT id, tool_name, is_enabled FROM tool_registrations WHERE endpoint_id = ?",
            (endpoint_id,),
        )
        skills_all = self._db.fetch_all("SELECT id, skill_key, name, required_endpoints_json FROM skills")
        referencing_skills = []
        for s in skills_all:
            try:
                req_eps = json.loads(s["required_endpoints_json"] or "[]")
            except json.JSONDecodeError:
                req_eps = []
            if ep["path"] in req_eps or ep["name"] in req_eps or str(endpoint_id) in [str(x) for x in req_eps]:
                referencing_skills.append({"id": s["id"], "skill_key": s["skill_key"], "name": s["name"]})

        return {
            "endpoint_id": endpoint_id,
            "name": ep["name"],
            "path": ep["path"],
            "can_delete": not (tools or referencing_skills),
            "dependencies": {
                "tools": tools,
                "skills": referencing_skills,
            },
        }

    def delete_endpoint(
        self,
        endpoint_id: int,
        *,
        confirm_cascade: bool = False,
        actor_id: str,
        actor_role: str,
    ) -> dict[str, Any]:
        dep_report = self.check_dependencies(endpoint_id)
        deps = dep_report["dependencies"]
        has_deps = bool(deps["tools"] or deps["skills"])
        if has_deps and not confirm_cascade:
            raise AppError(
                "Endpoint is referenced by tools or skills. Confirm dependency cleanup before deleting.",
                status_code=409,
                error_code="endpoint_has_dependencies",
                details=deps,
            )
        existing = self.get_endpoint(endpoint_id)
        fs_sync: dict[str, Any] | None = None
        if self._scaffolding is not None:
            sys_row = self._db.fetch_one(
                "SELECT system_key, is_builtin FROM systems WHERE id = ?", (existing["system_id"],)
            )
            if sys_row and not sys_row["is_builtin"]:
                fs_sync = self._scaffolding.delete_endpoint_files(
                    sys_row["system_key"],
                    endpoint_name=existing["name"],
                    method=existing["method"],
                    path=existing["path"],
                    actor_id=actor_id,
                    actor_role=actor_role,
                )
        if confirm_cascade and deps["tools"]:
            # Never leave orphaned tool registrations
            self._db.execute_update(
                "DELETE FROM tool_registrations WHERE endpoint_id = ?", (endpoint_id,)
            )
        self._db.execute_update("DELETE FROM endpoints WHERE id = ?", (endpoint_id,))
        self._audit.record_audit(
            actor_id=actor_id,
            actor_role=actor_role,
            action="endpoint.delete",
            resource_type="endpoint",
            resource_id=str(endpoint_id),
            before=existing,
            after={"deleted": True, "cascade_confirmed": confirm_cascade, "filesystem_sync": fs_sync},
        )
        result: dict[str, Any] = {
            "deleted": True,
            "endpoint_id": endpoint_id,
            "dependencies_removed": deps,
        }
        if fs_sync is not None:
            result["filesystem_sync"] = fs_sync
        return result
