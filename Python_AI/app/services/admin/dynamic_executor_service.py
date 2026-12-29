from __future__ import annotations

import json
import os
import re
import time
from typing import Any

from app.core.config import Settings
from app.core.exceptions import AppError
from app.infrastructure.database.platform_db import PlatformDatabase
from app.infrastructure.http.client import SharedHTTPClient, normalize_base_url, validate_api_path
from app.infrastructure.security.ssrf import validate_external_url
from app.services.admin.audit_service import AuditService
from app.services.admin.parameter_validator import (
    normalize_parameter_defs,
    validate_and_split_parameters,
)

_PATH_PARAM_RE = re.compile(r"\{([a-zA-Z0-9_]+)\}")


def _validate_simple_schema(data: dict[str, Any], schema: dict[str, Any], label: str) -> None:
    """Validate required fields and basic JSON-schema types when schema is defined."""
    if not schema:
        return
    required = schema.get("required")
    if isinstance(required, list):
        missing = [f for f in required if f not in data or data[f] is None]
        if missing:
            raise AppError(
                f"Missing required {label} fields: {', '.join(str(m) for m in missing)}",
                status_code=400,
                error_code="schema_validation_error",
            )
    properties = schema.get("properties")
    if isinstance(properties, dict):
        type_map: dict[str, tuple[type, ...]] = {
            "string": (str,),
            "integer": (int,),
            "number": (int, float),
            "boolean": (bool,),
            "object": (dict,),
            "array": (list,),
        }
        for key, spec in properties.items():
            if key not in data or data[key] is None or not isinstance(spec, dict):
                continue
            expected_type = spec.get("type")
            if expected_type in type_map:
                # In Python bool is a subclass of int; reject bool for int/number
                if expected_type in {"integer", "number"} and isinstance(data[key], bool):
                    raise AppError(
                        f"Invalid type for {label}.{key}: expected {expected_type}.",
                        status_code=400,
                        error_code="schema_validation_error",
                    )
                if not isinstance(data[key], type_map[expected_type]):
                    raise AppError(
                        f"Invalid type for {label}.{key}: expected {expected_type}.",
                        status_code=400,
                        error_code="schema_validation_error",
                    )


class DynamicExecutorService:
    """Controlled dynamic API executor backed strictly by SharedHTTPClient & SSRF checks."""

    def __init__(
        self,
        db: PlatformDatabase,
        settings: Settings,
        primary_http_client: SharedHTTPClient,
        audit: AuditService,
    ) -> None:
        self._db = db
        self._settings = settings
        self._primary_http = primary_http_client
        self._audit = audit
        self._extra_clients: dict[str, SharedHTTPClient] = {}

    async def close(self) -> None:
        for client in self._extra_clients.values():
            await client.close()
        self._extra_clients.clear()

    def _get_http_client(self, base_url: str, *, timeout: float) -> SharedHTTPClient:
        normalized = normalize_base_url(base_url)
        if normalized == self._primary_http.base_url:
            return self._primary_http
        if normalized not in self._extra_clients:
            self._extra_clients[normalized] = SharedHTTPClient(
                base_url=normalized,
                timeout=timeout,
                verify_ssl=self._settings.dotnet_api_verify_ssl,
                max_retries=self._settings.http_max_retries,
                retry_backoff_seconds=self._settings.http_retry_backoff_seconds,
                system_label="Dynamic External API",
            )
        return self._extra_clients[normalized]

    def _resolve_auth_token(
        self,
        system: dict[str, Any],
        *,
        user_token: str | None = None,
    ) -> str | None:
        scheme = (system.get("auth_scheme") or "none").strip().lower()
        if scheme == "none":
            return None
        if scheme == "bearer_user":
            return user_token
        if scheme == "bearer_env":
            env_name = (system.get("auth_env_var") or "").strip()
            if env_name == "DOTNET_API_TOKEN":
                return self._settings.dotnet_api_token or os.environ.get(env_name)
            return os.environ.get(env_name) if env_name else None
        return None

    async def execute_endpoint(
        self,
        *,
        endpoint_id: int,
        params: dict[str, Any] | None = None,
        body: dict[str, Any] | None = None,
        actor: str,
        user_role: str,
        user_token: str | None = None,
        response_language: str = "en",
    ) -> dict[str, Any]:
        endpoint = self._db.fetch_one("SELECT * FROM endpoints WHERE id = ?", (endpoint_id,))
        if not endpoint:
            raise AppError("Endpoint not found.", status_code=404, error_code="endpoint_not_found")
        if not endpoint["is_enabled"]:
            raise AppError("Endpoint is disabled.", status_code=403, error_code="endpoint_disabled")

        system = self._db.fetch_one("SELECT * FROM systems WHERE id = ?", (endpoint["system_id"],))
        if not system or not system["is_enabled"]:
            raise AppError("Target system is disabled or unavailable.", status_code=403, error_code="system_disabled")

        method = str(endpoint["method"]).upper()
        if method == "DELETE" and not endpoint["delete_permitted"]:
            raise AppError(
                "DELETE execution is not permitted on this endpoint.",
                status_code=403,
                error_code="delete_not_permitted",
            )
        if endpoint["auth_required"] and user_role != "admin" and not user_token:
            raise AppError("Authentication required for this endpoint.", status_code=401, error_code="auth_required")

        validate_external_url(
            system["base_url"],
            allowed_domains=self._settings.allowed_external_domains,
            allow_localhost=self._settings.ssrf_allow_localhost,
        )

        # Validate, coerce, apply defaults, strip unexpected keys, and split by location
        param_defs = normalize_parameter_defs(endpoint.get("parameters_json") or "[]")
        raw_path = str(endpoint["path"])
        if param_defs:
            split = validate_and_split_parameters(
                param_defs,
                raw_params=params,
                raw_body=body,
            )
            path_values = dict(split["path"])
            query_params = dict(split["query"])
            validated_body: dict[str, Any] | None = split["body"] or body
        else:
            path_values = dict(params or {})
            query_params = dict(params or {})
            validated_body = body

        def _replace_path_param(match: re.Match[str]) -> str:
            key = match.group(1)
            if key in path_values and path_values[key] is not None:
                val = str(path_values.pop(key))
                query_params.pop(key, None)
            elif key in query_params and query_params[key] is not None:
                val = str(query_params.pop(key))
            else:
                raise AppError(
                    f"Missing required path parameter '{key}'.",
                    status_code=400,
                    error_code="missing_path_param",
                )
            if "/" in val or ".." in val:
                raise AppError(f"Invalid path parameter '{key}'.", status_code=400, error_code="invalid_path_param")
            return val

        resolved_path = _PATH_PARAM_RE.sub(_replace_path_param, raw_path)
        validate_api_path(resolved_path)

        req_schema = json.loads(endpoint.get("request_schema_json") or "{}")
        if validated_body is not None and not param_defs:
            _validate_simple_schema(validated_body, req_schema, "body")

        http_client = self._get_http_client(
            system["base_url"],
            timeout=float(endpoint.get("timeout_seconds") or 30.0),
        )
        token = self._resolve_auth_token(system, user_token=user_token)

        started = time.perf_counter()
        try:
            result = await http_client.request(
                method,
                resolved_path,
                params=query_params or None,
                json_body=validated_body,
                access_token=token,
                response_language=response_language,
            )
            elapsed_ms = (time.perf_counter() - started) * 1000
            self._audit.record_execution_log(
                executor_type="dynamic_api",
                target=f"{system['system_key']}:{method} {resolved_path}",
                status_code=200,
                duration_ms=elapsed_ms,
                actor=actor,
                details={"endpoint_id": endpoint_id},
            )
            return {
                "status": "ok",
                "system": system["system_key"],
                "endpoint": endpoint["name"],
                "method": method,
                "path": resolved_path,
                "duration_ms": round(elapsed_ms, 2),
                "data": result,
            }
        except AppError as exc:
            elapsed_ms = (time.perf_counter() - started) * 1000
            self._audit.record_execution_log(
                executor_type="dynamic_api",
                target=f"{system['system_key']}:{method} {resolved_path}",
                status_code=exc.status_code,
                duration_ms=elapsed_ms,
                actor=actor,
                details={"endpoint_id": endpoint_id, "error_code": exc.error_code},
            )
            raise
