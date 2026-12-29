from __future__ import annotations

import json
from typing import Any

from app.core.exceptions import AppError
from app.infrastructure.database.platform_db import PlatformDatabase, utc_now_iso
from app.services.admin.audit_service import AuditService
from app.services.admin.schemas import SkillCreateRequest, SkillUpdateRequest


class SkillManagementService:
    """Manages AI Skills configuration, system assignment, and pre-publish testing."""

    def __init__(self, db: PlatformDatabase, audit: AuditService) -> None:
        self._db = db
        self._audit = audit

    @staticmethod
    def _format(row: dict[str, Any]) -> dict[str, Any]:
        return {
            **row,
            "is_enabled": bool(row["is_enabled"]),
            "is_builtin": bool(row["is_builtin"]),
            "required_tools": json.loads(row.get("required_tools_json") or "[]"),
            "required_endpoints": json.loads(row.get("required_endpoints_json") or "[]"),
        }

    def list_skills(self, *, only_enabled: bool = False) -> list[dict[str, Any]]:
        sql = "SELECT * FROM skills"
        if only_enabled:
            sql += " WHERE is_enabled = 1"
        sql += " ORDER BY skill_key ASC"
        return [self._format(r) for r in self._db.fetch_all(sql)]

    def get_skill(self, skill_id: int) -> dict[str, Any]:
        row = self._db.fetch_one("SELECT * FROM skills WHERE id = ?", (skill_id,))
        if not row:
            raise AppError("Skill not found.", status_code=404, error_code="skill_not_found")
        return self._format(row)

    def create_skill(
        self,
        req: SkillCreateRequest,
        *,
        actor_id: str,
        actor_role: str,
    ) -> dict[str, Any]:
        if self._db.fetch_one("SELECT id FROM skills WHERE skill_key = ?", (req.skill_key,)):
            raise AppError(f"Skill '{req.skill_key}' already exists.", status_code=409, error_code="skill_exists")
        if req.system_id is not None and not self._db.fetch_one("SELECT id FROM systems WHERE id = ?", (req.system_id,)):
            raise AppError("Assigned system not found.", status_code=404, error_code="system_not_found")

        now = utc_now_iso()
        new_id = self._db.execute(
            """
            INSERT INTO skills (
                skill_key, name, description, system_id, instructions,
                required_tools_json, required_endpoints_json,
                is_enabled, is_builtin, version, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, 1, ?, ?)
            """,
            (
                req.skill_key,
                req.name,
                req.description,
                req.system_id,
                req.instructions,
                json.dumps(req.required_tools, ensure_ascii=False),
                json.dumps(req.required_endpoints, ensure_ascii=False),
                1 if req.is_enabled else 0,
                now,
                now,
            ),
        )
        created = self.get_skill(new_id)
        self._audit.record_audit(
            actor_id=actor_id,
            actor_role=actor_role,
            action="skill.create",
            resource_type="skill",
            resource_id=str(new_id),
            after=created,
        )
        return created

    def update_skill(
        self,
        skill_id: int,
        req: SkillUpdateRequest,
        *,
        actor_id: str,
        actor_role: str,
    ) -> dict[str, Any]:
        existing = self._db.fetch_one("SELECT * FROM skills WHERE id = ?", (skill_id,))
        if not existing:
            raise AppError("Skill not found.", status_code=404, error_code="skill_not_found")
        if req.system_id is not None and not self._db.fetch_one("SELECT id FROM systems WHERE id = ?", (req.system_id,)):
            raise AppError("Assigned system not found.", status_code=404, error_code="system_not_found")

        now = utc_now_iso()
        self._db.execute_update(
            """
            UPDATE skills
            SET name = ?, description = ?, system_id = ?, instructions = ?,
                required_tools_json = ?, required_endpoints_json = ?,
                is_enabled = ?, version = version + 1, updated_at = ?
            WHERE id = ?
            """,
            (
                req.name if req.name is not None else existing["name"],
                req.description if req.description is not None else existing["description"],
                req.system_id if req.system_id is not None else existing["system_id"],
                req.instructions if req.instructions is not None else existing["instructions"],
                json.dumps(req.required_tools, ensure_ascii=False)
                if req.required_tools is not None
                else existing["required_tools_json"],
                json.dumps(req.required_endpoints, ensure_ascii=False)
                if req.required_endpoints is not None
                else existing["required_endpoints_json"],
                (1 if req.is_enabled else 0) if req.is_enabled is not None else existing["is_enabled"],
                now,
                skill_id,
            ),
        )
        updated = self.get_skill(skill_id)
        self._audit.record_audit(
            actor_id=actor_id,
            actor_role=actor_role,
            action="skill.update",
            resource_type="skill",
            resource_id=str(skill_id),
            before=existing,
            after=updated,
        )
        return updated

    def delete_skill(self, skill_id: int, *, actor_id: str, actor_role: str) -> dict[str, Any]:
        existing = self.get_skill(skill_id)
        self._db.execute_update("DELETE FROM skills WHERE id = ?", (skill_id,))
        self._audit.record_audit(
            actor_id=actor_id,
            actor_role=actor_role,
            action="skill.delete",
            resource_type="skill",
            resource_id=str(skill_id),
            before=existing,
            after={"deleted": True},
        )
        return {"deleted": True, "skill_id": skill_id}

    def test_skill(self, skill_id: int) -> dict[str, Any]:
        """Validate skill instructions and verify all required tools/endpoints are enabled."""
        skill = self.get_skill(skill_id)
        issues: list[str] = []
        if not skill["instructions"].strip():
            issues.append("Skill instructions are empty.")

        for tool_name in skill["required_tools"]:
            row = self._db.fetch_one(
                "SELECT is_enabled FROM tool_registrations WHERE tool_name = ?",
                (tool_name,),
            )
            if not row:
                issues.append(f"Required tool '{tool_name}' is not registered.")
            elif not row["is_enabled"]:
                issues.append(f"Required tool '{tool_name}' is disabled.")

        for ep_ref in skill["required_endpoints"]:
            row = self._db.fetch_one(
                "SELECT is_enabled FROM endpoints WHERE path = ? OR name = ? LIMIT 1",
                (ep_ref, ep_ref),
            )
            if not row:
                issues.append(f"Required endpoint '{ep_ref}' does not exist.")
            elif not row["is_enabled"]:
                issues.append(f"Required endpoint '{ep_ref}' is disabled.")

        return {
            "skill_id": skill_id,
            "skill_key": skill["skill_key"],
            "valid": len(issues) == 0,
            "issues": issues,
        }
