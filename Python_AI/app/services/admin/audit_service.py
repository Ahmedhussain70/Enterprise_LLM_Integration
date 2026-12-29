from __future__ import annotations

import json
from typing import Any

from app.core.logging import redact_sensitive_text
from app.infrastructure.database.platform_db import PlatformDatabase, utc_now_iso


def _safe_json(data: Any) -> str:
    raw = json.dumps(data if data is not None else {}, ensure_ascii=False, default=str)
    return redact_sensitive_text(raw)


class AuditService:
    """Writes immutable audit and execution logs with secret redaction."""

    def __init__(self, db: PlatformDatabase) -> None:
        self._db = db

    def record_audit(
        self,
        *,
        actor_id: str,
        actor_role: str,
        action: str,
        resource_type: str,
        resource_id: str = "",
        before: Any = None,
        after: Any = None,
        ip_address: str = "",
    ) -> int:
        return self._db.execute(
            """
            INSERT INTO audit_logs (
                actor_id, actor_role, action, resource_type, resource_id,
                before_json, after_json, ip_address, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                actor_id,
                actor_role,
                action,
                resource_type,
                str(resource_id),
                _safe_json(before),
                _safe_json(after),
                ip_address,
                utc_now_iso(),
            ),
        )

    def record_execution_log(
        self,
        *,
        executor_type: str,
        target: str,
        actor: str,
        status_code: int | None = None,
        duration_ms: float = 0.0,
        details: Any = None,
        job_id: int | None = None,
    ) -> int:
        return self._db.execute(
            """
            INSERT INTO execution_logs (
                job_id, executor_type, target, status_code, duration_ms,
                actor, details_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                job_id,
                executor_type,
                target,
                status_code,
                float(duration_ms),
                actor,
                _safe_json(details),
                utc_now_iso(),
            ),
        )

    def list_audit_logs(self, *, limit: int = 100) -> list[dict[str, Any]]:
        return self._db.fetch_all(
            "SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?",
            (max(1, min(limit, 500)),),
        )

    def list_execution_logs(self, *, limit: int = 100) -> list[dict[str, Any]]:
        return self._db.fetch_all(
            "SELECT * FROM execution_logs ORDER BY id DESC LIMIT ?",
            (max(1, min(limit, 500)),),
        )
