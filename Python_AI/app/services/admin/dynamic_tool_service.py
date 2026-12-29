from __future__ import annotations

import json
from typing import Any

from app.core.exceptions import AppError
from app.infrastructure.database.platform_db import PlatformDatabase, utc_now_iso
from app.services.admin.audit_service import AuditService
from app.services.admin.dynamic_executor_service import DynamicExecutorService
from app.services.admin.schemas import ToolCreateRequest, ToolUpdateRequest
from app.services.tool_registry import ToolRegistry


class DynamicToolService:
    """Manages dynamic AI tool registrations and role-based tool visibility."""

    def __init__(
        self,
        db: PlatformDatabase,
        tool_registry: ToolRegistry,
        executor: DynamicExecutorService,
        audit: AuditService,
    ) -> None:
        self._db = db
        self._registry = tool_registry
        self._executor = executor
        self._audit = audit

    @staticmethod
    def _format(row: dict[str, Any]) -> dict[str, Any]:
        return {
            **row,
            "is_enabled": bool(row["is_enabled"]),
            "is_builtin": bool(row["is_builtin"]),
            "input_schema": json.loads(row.get("input_schema_json") or "{}"),
            "allowed_roles": json.loads(row.get("allowed_roles_json") or '["admin","user"]'),
        }

    def list_tools(self) -> list[dict[str, Any]]:
        rows = self._db.fetch_all(
            """
            SELECT t.*, s.system_key, e.path AS endpoint_path, e.method AS endpoint_method
            FROM tool_registrations t
            JOIN systems s ON s.id = t.system_id
            LEFT JOIN endpoints e ON e.id = t.endpoint_id
            ORDER BY t.is_builtin DESC, t.tool_name ASC
            """
        )
        return [self._format(r) for r in rows]

    def get_tool(self, tool_id: int) -> dict[str, Any]:
        row = self._db.fetch_one(
            """
            SELECT t.*, s.system_key, e.path AS endpoint_path, e.method AS endpoint_method
            FROM tool_registrations t
            JOIN systems s ON s.id = t.system_id
            LEFT JOIN endpoints e ON e.id = t.endpoint_id
            WHERE t.id = ?
            """,
            (tool_id,),
        )
        if not row:
            raise AppError("Tool registration not found.", status_code=404, error_code="tool_not_found")
        return self._format(row)

    def create_tool(
        self,
        req: ToolCreateRequest,
        *,
        actor_id: str,
        actor_role: str,
    ) -> dict[str, Any]:
        if self._db.fetch_one("SELECT id FROM tool_registrations WHERE tool_name = ?", (req.tool_name,)):
            raise AppError(f"Tool '{req.tool_name}' already exists.", status_code=409, error_code="tool_exists")
        if not self._db.fetch_one("SELECT id FROM systems WHERE id = ?", (req.system_id,)):
            raise AppError("Target system not found.", status_code=404, error_code="system_not_found")
        if req.endpoint_id is not None:
            ep = self._db.fetch_one("SELECT id, system_id FROM endpoints WHERE id = ?", (req.endpoint_id,))
            if not ep:
                raise AppError("Target endpoint not found.", status_code=404, error_code="endpoint_not_found")
            if int(ep["system_id"]) != req.system_id:
                raise AppError("Endpoint belongs to a different system.", status_code=400, error_code="system_mismatch")

        now = utc_now_iso()
        new_id = self._db.execute(
            """
            INSERT INTO tool_registrations (
                tool_name, system_id, endpoint_id, description,
                input_schema_json, allowed_roles_json, is_enabled, is_builtin,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
            """,
            (
                req.tool_name,
                req.system_id,
                req.endpoint_id,
                req.description,
                json.dumps(req.input_schema, ensure_ascii=False),
                json.dumps(req.allowed_roles, ensure_ascii=False),
                1 if req.is_enabled else 0,
                now,
                now,
            ),
        )
        created = self.get_tool(new_id)
        self._audit.record_audit(
            actor_id=actor_id,
            actor_role=actor_role,
            action="tool.create",
            resource_type="tool",
            resource_id=str(new_id),
            after=created,
        )
        return created

    def update_tool(
        self,
        tool_id: int,
        req: ToolUpdateRequest,
        *,
        actor_id: str,
        actor_role: str,
    ) -> dict[str, Any]:
        existing = self._db.fetch_one("SELECT * FROM tool_registrations WHERE id = ?", (tool_id,))
        if not existing:
            raise AppError("Tool registration not found.", status_code=404, error_code="tool_not_found")

        now = utc_now_iso()
        self._db.execute_update(
            """
            UPDATE tool_registrations
            SET system_id = ?, endpoint_id = ?, description = ?,
                input_schema_json = ?, allowed_roles_json = ?,
                is_enabled = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                req.system_id if req.system_id is not None else existing["system_id"],
                req.endpoint_id if req.endpoint_id is not None else existing["endpoint_id"],
                req.description if req.description is not None else existing["description"],
                json.dumps(req.input_schema, ensure_ascii=False)
                if req.input_schema is not None
                else existing["input_schema_json"],
                json.dumps(req.allowed_roles, ensure_ascii=False)
                if req.allowed_roles is not None
                else existing["allowed_roles_json"],
                (1 if req.is_enabled else 0) if req.is_enabled is not None else existing["is_enabled"],
                now,
                tool_id,
            ),
        )
        updated = self.get_tool(tool_id)
        self._audit.record_audit(
            actor_id=actor_id,
            actor_role=actor_role,
            action="tool.update",
            resource_type="tool",
            resource_id=str(tool_id),
            before=existing,
            after=updated,
        )
        return updated

    def delete_tool(self, tool_id: int, *, actor_id: str, actor_role: str) -> dict[str, Any]:
        existing = self.get_tool(tool_id)
        self._db.execute_update("DELETE FROM tool_registrations WHERE id = ?", (tool_id,))
        self._audit.record_audit(
            actor_id=actor_id,
            actor_role=actor_role,
            action="tool.delete",
            resource_type="tool",
            resource_id=str(tool_id),
            before=existing,
            after={"deleted": True},
        )
        return {"deleted": True, "tool_id": tool_id}

    async def test_tool(
        self,
        tool_id: int,
        *,
        params: dict[str, Any],
        actor: str,
        user_role: str,
    ) -> dict[str, Any]:
        tool = self.get_tool(tool_id)
        if tool["is_builtin"] and tool["tool_name"] in self._registry.get_tools():
            res = await self._registry.execute(tool["tool_name"], params)
            return {"status": "ok", "tool_name": tool["tool_name"], "data": res}
        if tool["endpoint_id"] is None:
            raise AppError("Tool has no linked endpoint to test.", status_code=400, error_code="tool_no_endpoint")
        return await self._executor.execute_endpoint(
            endpoint_id=int(tool["endpoint_id"]),
            params=params,
            actor=actor,
            user_role=user_role,
        )
