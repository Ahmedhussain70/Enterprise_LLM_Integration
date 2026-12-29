from __future__ import annotations

import json
from typing import Any

from app.core.config import Settings
from app.infrastructure.database.platform_db import PlatformDatabase, utc_now_iso
from app.services.admin.audit_service import AuditService
from app.services.admin.schemas import RuntimeConfigUpdateRequest


class RuntimeConfigService:
    """
    Manages non-secret AI runtime settings only.
    Secrets (API keys, JWT secret, tokens) remain strictly static in .env and are never exposed or modified here.
    """

    def __init__(
        self,
        db: PlatformDatabase,
        settings: Settings,
        audit: AuditService,
    ) -> None:
        self._db = db
        self._settings = settings
        self._audit = audit

    def get_public_config(self) -> dict[str, Any]:
        return {
            "ai_provider": self._settings.ai_provider,
            "gemini_model": self._settings.gemini_model,
            "claude_model": self._settings.claude_model,
            "vector_top_k": self._settings.vector_top_k,
            "cache_ttl_seconds": self._settings.cache_ttl_seconds,
            "answer_cache_ttl_seconds": self._settings.answer_cache_ttl_seconds,
            "conversation_ttl_seconds": self._settings.conversation_ttl_seconds,
            # Boolean status indicators only — never expose raw secrets
            "secrets_status": {
                "gemini_api_key_configured": bool(self._settings.gemini_api_key),
                "anthropic_api_key_configured": bool(self._settings.anthropic_api_key),
                "auth_jwt_secret_configured": bool(self._settings.auth_jwt_secret),
                "dotnet_api_token_configured": bool(self._settings.dotnet_api_token),
            },
        }

    def update_config(
        self,
        req: RuntimeConfigUpdateRequest,
        *,
        actor_id: str,
        actor_role: str,
    ) -> dict[str, Any]:
        before = self.get_public_config()
        updates = req.model_dump(exclude_none=True)
        for field_name, val in updates.items():
            setattr(self._settings, field_name, val)
            latest = self._db.fetch_one(
                "SELECT MAX(version) AS max_ver FROM runtime_config_versions WHERE config_key = ?",
                (field_name,),
            )
            next_ver = int((latest or {}).get("max_ver") or 0) + 1
            self._db.execute(
                """
                INSERT INTO runtime_config_versions (config_key, value_json, updated_by, version, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (field_name, json.dumps(val), actor_id, next_ver, utc_now_iso()),
            )
        after = self.get_public_config()
        self._audit.record_audit(
            actor_id=actor_id,
            actor_role=actor_role,
            action="runtime_config.update",
            resource_type="runtime_config",
            resource_id="global",
            before=before,
            after=after,
        )
        return after

    def list_history(self, *, limit: int = 50) -> list[dict[str, Any]]:
        return self._db.fetch_all(
            "SELECT * FROM runtime_config_versions ORDER BY id DESC LIMIT ?",
            (max(1, min(limit, 200)),),
        )
