from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


_SCHEMA_SQL = """
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS systems (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    system_key TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    base_url TEXT NOT NULL,
    auth_scheme TEXT NOT NULL DEFAULT 'none',
    auth_env_var TEXT NOT NULL DEFAULT '',
    is_builtin INTEGER NOT NULL DEFAULT 0,
    is_enabled INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'active',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS endpoints (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    system_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    method TEXT NOT NULL CHECK (method IN ('GET', 'POST', 'PUT', 'PATCH', 'DELETE')),
    path TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    parameters_json TEXT NOT NULL DEFAULT '{}',
    request_schema_json TEXT NOT NULL DEFAULT '{}',
    response_schema_json TEXT NOT NULL DEFAULT '{}',
    auth_required INTEGER NOT NULL DEFAULT 0,
    timeout_seconds REAL NOT NULL DEFAULT 30.0,
    is_enabled INTEGER NOT NULL DEFAULT 1,
    is_builtin INTEGER NOT NULL DEFAULT 0,
    delete_permitted INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (system_id) REFERENCES systems(id) ON DELETE CASCADE,
    UNIQUE (system_id, method, path),
    UNIQUE (system_id, name)
);

CREATE INDEX IF NOT EXISTS idx_endpoints_system_id ON endpoints(system_id);

CREATE TABLE IF NOT EXISTS skills (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    skill_key TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    system_id INTEGER NULL,
    instructions TEXT NOT NULL DEFAULT '',
    required_tools_json TEXT NOT NULL DEFAULT '[]',
    required_endpoints_json TEXT NOT NULL DEFAULT '[]',
    is_enabled INTEGER NOT NULL DEFAULT 1,
    is_builtin INTEGER NOT NULL DEFAULT 0,
    version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (system_id) REFERENCES systems(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_skills_system_id ON skills(system_id);

CREATE TABLE IF NOT EXISTS tool_registrations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tool_name TEXT NOT NULL UNIQUE,
    system_id INTEGER NOT NULL,
    endpoint_id INTEGER NULL,
    description TEXT NOT NULL DEFAULT '',
    input_schema_json TEXT NOT NULL DEFAULT '{}',
    allowed_roles_json TEXT NOT NULL DEFAULT '["admin","user"]',
    is_enabled INTEGER NOT NULL DEFAULT 1,
    is_builtin INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (system_id) REFERENCES systems(id) ON DELETE CASCADE,
    FOREIGN KEY (endpoint_id) REFERENCES endpoints(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_tools_system_id ON tool_registrations(system_id);
CREATE INDEX IF NOT EXISTS idx_tools_endpoint_id ON tool_registrations(endpoint_id);

CREATE TABLE IF NOT EXISTS execution_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    command_type TEXT NOT NULL,
    target_system TEXT NOT NULL DEFAULT '',
    target_endpoint TEXT NOT NULL DEFAULT '',
    initiated_by TEXT NOT NULL,
    status TEXT NOT NULL CHECK (
        status IN (
            'PENDING',
            'VALIDATING',
            'EXECUTING',
            'TESTING',
            'AWAITING_APPROVAL',
            'COMPLETED',
            'FAILED',
            'ROLLED_BACK'
        )
    ),
    payload_json TEXT NOT NULL DEFAULT '{}',
    validation_result_json TEXT NOT NULL DEFAULT '{}',
    test_result_json TEXT NOT NULL DEFAULT '{}',
    git_branch TEXT NOT NULL DEFAULT '',
    git_diff TEXT NOT NULL DEFAULT '',
    rollback_snapshot_json TEXT NOT NULL DEFAULT '{}',
    error_message TEXT NOT NULL DEFAULT '',
    started_at TEXT NOT NULL,
    completed_at TEXT NULL
);

CREATE INDEX IF NOT EXISTS idx_jobs_status ON execution_jobs(status);
CREATE INDEX IF NOT EXISTS idx_jobs_target_system ON execution_jobs(target_system);

CREATE TABLE IF NOT EXISTS execution_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id INTEGER NULL,
    executor_type TEXT NOT NULL,
    target TEXT NOT NULL,
    status_code INTEGER NULL,
    duration_ms REAL NOT NULL DEFAULT 0.0,
    actor TEXT NOT NULL,
    details_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    FOREIGN KEY (job_id) REFERENCES execution_jobs(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_exec_logs_job_id ON execution_logs(job_id);
CREATE INDEX IF NOT EXISTS idx_exec_logs_created_at ON execution_logs(created_at);

CREATE TABLE IF NOT EXISTS approval_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id INTEGER NOT NULL,
    decision TEXT NOT NULL CHECK (decision IN ('APPROVED', 'REJECTED')),
    reviewed_by TEXT NOT NULL,
    comment TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    FOREIGN KEY (job_id) REFERENCES execution_jobs(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_approvals_job_id ON approval_records(job_id);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor_id TEXT NOT NULL,
    actor_role TEXT NOT NULL,
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id TEXT NOT NULL DEFAULT '',
    before_json TEXT NOT NULL DEFAULT '{}',
    after_json TEXT NOT NULL DEFAULT '{}',
    ip_address TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_audit_action ON audit_logs(action);
CREATE INDEX IF NOT EXISTS idx_audit_created_at ON audit_logs(created_at);

CREATE TABLE IF NOT EXISTS runtime_config_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    config_key TEXT NOT NULL,
    value_json TEXT NOT NULL,
    updated_by TEXT NOT NULL,
    version INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (config_key, version)
);

CREATE INDEX IF NOT EXISTS idx_runtime_cfg_key ON runtime_config_versions(config_key);

CREATE TABLE IF NOT EXISTS roles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role_id INTEGER NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    last_login_at TEXT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (role_id) REFERENCES roles(id) ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);
CREATE INDEX IF NOT EXISTS idx_users_role_id ON users(role_id);

CREATE TABLE IF NOT EXISTS user_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    token_jti TEXT NOT NULL UNIQUE,
    user_id INTEGER NOT NULL,
    expires_at INTEGER NOT NULL,
    revoked_at TEXT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_user_sessions_jti ON user_sessions(token_jti);
CREATE INDEX IF NOT EXISTS idx_user_sessions_user_id ON user_sessions(user_id);
"""


class PlatformDatabase:
    """Thread-safe SQLite persistence for platform metadata (never stores secrets)."""

    def __init__(self, db_path: str) -> None:
        self._db_path = db_path
        self._lock = threading.RLock()
        self._conn: sqlite3.Connection | None = None

    def startup(self) -> None:
        if self._conn is not None:
            return
        if self._db_path != ":memory:":
            Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self._db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.executescript(_SCHEMA_SQL)
        conn.commit()
        self._conn = conn

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None

    def _get_conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self.startup()
        assert self._conn is not None
        return self._conn

    def fetch_all(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        with self._lock:
            cur = self._get_conn().execute(sql, params)
            return [dict(row) for row in cur.fetchall()]

    def fetch_one(self, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        with self._lock:
            cur = self._get_conn().execute(sql, params)
            row = cur.fetchone()
            return dict(row) if row is not None else None

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> int:
        with self._lock:
            conn = self._get_conn()
            cur = conn.execute(sql, params)
            conn.commit()
            return cur.lastrowid

    def execute_update(self, sql: str, params: tuple[Any, ...] = ()) -> int:
        with self._lock:
            conn = self._get_conn()
            cur = conn.execute(sql, params)
            conn.commit()
            return cur.rowcount

    def seed_from_runtime(
        self,
        *,
        base_url: str,
        timeout: float,
        default_tools: dict[str, dict[str, Any]],
    ) -> None:
        """Idempotently register existing Python system slices, endpoints, and tools."""
        from app.systems.accounting.endpoints import AccountingEndpoints
        from app.systems.ai_context.endpoints import AIContextEndpoints
        from app.systems.inventory.endpoints import InventoryEndpoints
        from app.systems.orders.endpoints import OrdersEndpoints

        now = utc_now_iso()
        # Seed default RBAC roles ('admin', 'user')
        for role_name, role_desc in (
            ("admin", "Platform administrator with full system, endpoint, tool, skill, and user management access."),
            ("user", "Regular authenticated user with access to authorized AI chatbot tools."),
        ):
            if not self.fetch_one("SELECT id FROM roles WHERE name = ?", (role_name,)):
                self.execute(
                    "INSERT INTO roles (name, description, created_at, updated_at) VALUES (?, ?, ?, ?)",
                    (role_name, role_desc, now, now),
                )

        builtin_systems: list[tuple[str, str, str, type[Any]]] = [
            (
                "accounting",
                "Accounting System",
                "Financial statements, ledger, receivables, payables, and sales summaries.",
                AccountingEndpoints,
            ),
            (
                "inventory",
                "Inventory System",
                "Products, categories, warehouses, stock levels, movements, and valuation.",
                InventoryEndpoints,
            ),
            (
                "orders",
                "Orders System",
                "Sales orders, purchase orders, returns, and unpaid orders.",
                OrdersEndpoints,
            ),
            (
                "ai_context",
                "AI Context System",
                "Upstream .NET health, data summary, and aggregated AI context feeds.",
                AIContextEndpoints,
            ),
        ]

        system_id_by_key: dict[str, int] = {}
        for sys_key, name, desc, ep_cls in builtin_systems:
            existing = self.fetch_one("SELECT id FROM systems WHERE system_key = ?", (sys_key,))
            if existing:
                sys_id = int(existing["id"])
            else:
                sys_id = self.execute(
                    """
                    INSERT INTO systems (
                        system_key, name, description, base_url, auth_scheme, auth_env_var,
                        is_builtin, is_enabled, status, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, 1, 1, 'active', ?, ?)
                    """,
                    (sys_key, name, desc, base_url, "bearer_env", "DOTNET_API_TOKEN", now, now),
                )
            system_id_by_key[sys_key] = sys_id

            # Introspect uppercase path constants directly from the system's Endpoints class
            base_prefix = getattr(ep_cls, "BASE", "")
            for attr, val in vars(ep_cls).items():
                if not attr.isupper() or attr == "BASE" or not isinstance(val, str):
                    continue
                ep_name = attr.lower()
                ep_path = val
                existing_ep = self.fetch_one(
                    "SELECT id FROM endpoints WHERE system_id = ? AND method = 'GET' AND path = ?",
                    (sys_id, ep_path),
                )
                if not existing_ep:
                    self.execute(
                        """
                        INSERT INTO endpoints (
                            system_id, name, method, path, description,
                            parameters_json, request_schema_json, response_schema_json,
                            auth_required, timeout_seconds, is_enabled, is_builtin,
                            delete_permitted, created_at, updated_at
                        ) VALUES (?, ?, 'GET', ?, ?, '{}', '{}', '{}', 0, ?, 1, 1, 0, ?, ?)
                        """,
                        (
                            sys_id,
                            ep_name,
                            ep_path,
                            f"{name} endpoint ({base_prefix})",
                            float(timeout),
                            now,
                            now,
                        ),
                    )

        # Seed built-in tools linked to their matching system and endpoint
        for tool_name, cfg in default_tools.items():
            existing_tool = self.fetch_one(
                "SELECT id FROM tool_registrations WHERE tool_name = ?", (tool_name,)
            )
            if existing_tool:
                continue
            path = str(cfg.get("path", ""))
            matched_ep = self.fetch_one(
                "SELECT id, system_id FROM endpoints WHERE path = ? LIMIT 1", (path,)
            )
            if matched_ep:
                sys_id = int(matched_ep["system_id"])
                ep_id: int | None = int(matched_ep["id"])
            else:
                sys_id = system_id_by_key["accounting"]
                ep_id = None

            self.execute(
                """
                INSERT INTO tool_registrations (
                    tool_name, system_id, endpoint_id, description,
                    input_schema_json, allowed_roles_json, is_enabled, is_builtin,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, 1, 1, ?, ?)
                """,
                (
                    tool_name,
                    sys_id,
                    ep_id,
                    str(cfg.get("description", tool_name)),
                    json.dumps(cfg.get("parameters", {}), ensure_ascii=False),
                    json.dumps(["admin", "user"]),
                    now,
                    now,
                ),
            )
