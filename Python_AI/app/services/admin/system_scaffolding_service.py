from __future__ import annotations

import ast
import json
import logging
import pprint
import re
from pathlib import Path
from typing import Any, Callable, TypeVar

from app.core.exceptions import AppError
from app.infrastructure.codegen.generator import CodeGeneratorService
from app.infrastructure.filesystem.backup_service import SystemBackupService
from app.infrastructure.filesystem.filesystem_service import SystemFilesystemService
from app.services.admin.audit_service import AuditService

logger = logging.getLogger(__name__)
T = TypeVar("T")


def _to_pascal_case(name: str) -> str:
    parts = [p for p in re.split(r"[^a-zA-Z0-9]+", name) if p]
    return "".join(p.upper() if len(p) <= 2 else p.capitalize() for p in parts)


def _normalize_subpath(system_key: str, raw_path: str) -> str:
    sub = raw_path if raw_path.startswith("/") else f"/{raw_path}"
    base_prefix = f"/api/{system_key}"
    if sub == base_prefix:
        return "/"
    if sub.startswith(base_prefix + "/"):
        return sub[len(base_prefix):]
    return sub


def _validate_python_files(paths: list[Path]) -> None:
    """Validate Python syntax for every existing .py file in paths (or directories inside paths)."""
    for target in paths:
        if target.is_dir():
            py_files = sorted(target.rglob("*.py"))
        elif target.is_file() and target.suffix == ".py":
            py_files = [target]
        else:
            continue
        for py_file in py_files:
            source = py_file.read_text(encoding="utf-8")
            try:
                ast.parse(source, filename=str(py_file))
            except SyntaxError as exc:
                raise AppError(
                    f"Generated Python syntax error in {py_file.name}: {exc.msg} (line {exc.lineno})",
                    status_code=500,
                    error_code="generated_syntax_error",
                ) from exc


def _render_system_config_py(
    *,
    system_key: str,
    name: str,
    description: str,
    base_url: str,
    auth_scheme: str,
    auth_env_var: str,
) -> str:
    return (
        'from __future__ import annotations\n\n'
        'import os\n\n'
        f'SYSTEM_KEY = {json.dumps(system_key)}\n'
        f'DISPLAY_NAME = {json.dumps(name)}\n'
        f'DESCRIPTION = {json.dumps(description)}\n'
        f'DEFAULT_BASE_URL = {json.dumps(base_url.rstrip("/"))}\n'
        f'AUTH_SCHEME = {json.dumps(auth_scheme)}\n'
        f'AUTH_ENV_VAR = {json.dumps(auth_env_var)}\n\n\n'
        'def get_base_url() -> str:\n'
        f'    """Resolve base URL from env ({system_key.upper()}_API_BASE_URL) or configured default."""\n'
        f'    return os.environ.get("{system_key.upper()}_API_BASE_URL", DEFAULT_BASE_URL).rstrip("/")\n\n\n'
        'def get_auth_token() -> str | None:\n'
        '    """Read auth token strictly from the configured environment variable name."""\n'
        '    if not AUTH_ENV_VAR:\n'
        '        return None\n'
        '    return os.environ.get(AUTH_ENV_VAR) or None\n'
    )


def _render_endpoints_init_py(endpoint_names: list[str]) -> str:
    lines = [
        "from __future__ import annotations",
        "",
        "from typing import Any",
        "",
    ]
    for ep_name in sorted(set(endpoint_names)):
        lines.append(f"from . import {ep_name} as _ep_{ep_name}")
    lines.extend(["", "ENDPOINT_MODULES: dict[str, Any] = {"])
    for ep_name in sorted(set(endpoint_names)):
        lines.append(f'    "{ep_name}": _ep_{ep_name},')
    lines.extend(["}", "", '__all__ = ["ENDPOINT_MODULES"]', ""])
    return "\n".join(lines)


def _render_executable_endpoint_py(
    *,
    system_key: str,
    endpoint_name: str,
    method: str,
    path: str,
    description: str,
    timeout_seconds: float,
    auth_required: bool,
    parameters: dict[str, Any],
) -> str:
    class_name = _to_pascal_case(endpoint_name) + "Params"
    meta = {
        "system_key": system_key,
        "name": endpoint_name,
        "method": method.upper(),
        "path": path,
        "description": description,
        "timeout_seconds": timeout_seconds,
        "auth_required": auth_required,
        "parameters": parameters,
    }
    param_lines: list[str] = []
    for p_name in parameters.keys():
        if re.match(r"^[a-zA-Z_][a-zA-Z0-9_]*$", str(p_name)):
            param_lines.append(f"    {p_name}: Any = None")
    if not param_lines:
        param_lines.append("    pass")
    params_body = "\n".join(param_lines)

    return (
        "from typing import Any\n\n"
        "from pydantic import BaseModel, ConfigDict\n\n"
        "from app.infrastructure.http.client import SharedHTTPClient\n\n"
        f"ENDPOINT_META: dict[str, Any] = {pprint.pformat(meta, sort_dicts=False)}\n\n\n"
        f"class {class_name}(BaseModel):\n"
        f'    """Validated parameters for {endpoint_name} ({method.upper()} {path})."""\n\n'
        '    model_config = ConfigDict(extra="allow")\n\n'
        f"{params_body}\n\n\n"
        "async def execute(\n"
        "    http_client: SharedHTTPClient,\n"
        "    *,\n"
        "    params: dict[str, Any] | None = None,\n"
        "    body: dict[str, Any] | None = None,\n"
        "    access_token: str | None = None,\n"
        '    response_language: str = "en",\n'
        ") -> Any:\n"
        f'    """Execute {method.upper()} {path} through the injected SharedHTTPClient."""\n'
        f"    validated = {class_name}(**(params or {{}})).model_dump(exclude_none=True)\n"
        "    return await http_client.request(\n"
        f'        "{method.upper()}",\n'
        f'        {json.dumps(path)},\n'
        "        params=validated if validated else None,\n"
        "        json_body=body,\n"
        "        access_token=access_token,\n"
        "        response_language=response_language,\n"
        "    )\n"
    )


class SystemScaffoldingService:
    """
    Synchronizes system and endpoint lifecycle operations with actual project files.
    Uses CodeGeneratorService (extend.py) + SystemFilesystemService + SystemBackupService
    with automatic rollback and audit logging.
    """

    def __init__(
        self,
        *,
        fs: SystemFilesystemService,
        backup: SystemBackupService,
        codegen: CodeGeneratorService,
        audit: AuditService,
    ) -> None:
        self._fs = fs
        self._backup = backup
        self._codegen = codegen
        self._audit = audit

    def _with_backup_and_rollback(
        self,
        label: str,
        paths: list[Path],
        fn: Callable[[], T],
        *,
        actor_id: str,
        actor_role: str,
        audit_action: str,
        resource_id: str,
        audit_details: dict[str, Any] | None = None,
    ) -> T:
        backup_dir = self._backup.create_backup(label, paths)
        try:
            result = fn()
            self._audit.record_audit(
                actor_id=actor_id,
                actor_role=actor_role,
                action=audit_action,
                resource_type="filesystem",
                resource_id=resource_id,
                after=audit_details or {"status": "ok"},
            )
            logger.info("Filesystem sync %s succeeded for %s", audit_action, resource_id)
            return result
        except Exception as exc:
            logger.warning("Filesystem sync %s failed for %s; restoring backup: %s", audit_action, resource_id, exc)
            self._backup.restore_backup(backup_dir)
            self._audit.record_audit(
                actor_id=actor_id,
                actor_role=actor_role,
                action=f"{audit_action}.rollback",
                resource_type="filesystem",
                resource_id=resource_id,
                after={"error": str(exc)},
            )
            if isinstance(exc, AppError):
                raise
            raise AppError(
                f"Filesystem synchronization failed and was rolled back: {exc}",
                status_code=500,
                error_code="filesystem_sync_failed",
            ) from exc

    # ------------------------------------------------------------------
    # System-level operations
    # ------------------------------------------------------------------

    def create_system_files(
        self,
        system_key: str,
        *,
        name: str = "",
        description: str = "",
        base_url: str = "",
        auth_scheme: str = "none",
        auth_env_var: str = "",
        pascal_name: str = "",
        actor_id: str = "system",
        actor_role: str = "admin",
    ) -> dict[str, Any]:
        key = self._fs.validate_system_key(system_key)
        paths = [
            *self._fs.get_all_system_paths(key),
            self._fs.get_container_file(),
            self._fs.get_v1_router_file(),
        ]

        def _op() -> dict[str, Any]:
            res = self._codegen.apply_to_workspace(
                "add-system",
                system_key=key,
                pascal_name=pascal_name or _to_pascal_case(name or key),
            )
            if not res["success"]:
                raise AppError(
                    res["stderr"] or res["stdout"] or "Failed to execute extend.cmd add-system.",
                    status_code=400,
                    error_code="codegen_failed",
                )
            sys_dir = self._fs.get_system_dir(key)
            _validate_python_files(paths)
            return {
                "generated": True,
                "command": res.get("command", ""),
                "returncode": res.get("returncode", 0),
                "system_dir": str(sys_dir),
                "stdout": res.get("stdout", ""),
                "stderr": res.get("stderr", ""),
            }

        return self._with_backup_and_rollback(
            f"create_{key}",
            paths,
            _op,
            actor_id=actor_id,
            actor_role=actor_role,
            audit_action="fs.system.create",
            resource_id=key,
        )

    def preview_remove_system(self, system_key: str) -> dict[str, Any]:
        key = self._fs.validate_system_key(system_key)
        return self._codegen.preview_action("remove-system", system_key=key)

    def update_system_metadata(
        self,
        system_key: str,
        *,
        name: str | None = None,
        description: str | None = None,
        actor_id: str = "system",
        actor_role: str = "admin",
    ) -> None:
        key = self._fs.validate_system_key(system_key)
        if not self._fs.system_exists_on_disk(key):
            return
        client_file = self._fs.get_system_dir(key) / "client.py"
        service_file = self._fs.get_service_file(key)
        targets = [p for p in (client_file, service_file) if p.is_file()]
        if not targets or (name is None and description is None):
            return

        def _op() -> None:
            desc_line = (description or name or key).replace('"""', "'")
            for target in targets:
                text = target.read_text(encoding="utf-8")
                updated = re.sub(
                    r'(class\s+\w+\([^)]*\):\s*\n\s*""")[^"]*(""")',
                    rf"\g<1>{desc_line}\g<2>",
                    text,
                    count=1,
                )
                if updated != text:
                    self._fs.atomic_write_text(target, updated)

        self._with_backup_and_rollback(
            f"meta_{key}",
            targets,
            _op,
            actor_id=actor_id,
            actor_role=actor_role,
            audit_action="fs.system.update_metadata",
            resource_id=key,
            audit_details={"name": name, "description": description},
        )

    def rename_system_files(
        self,
        old_key: str,
        new_key: str,
        *,
        actor_id: str = "system",
        actor_role: str = "admin",
    ) -> dict[str, Any]:
        src_key = self._fs.validate_system_key(old_key)
        dst_key = self._fs.validate_system_key(new_key)
        if src_key == dst_key:
            return {"renamed": False}
        if not self._fs.system_exists_on_disk(src_key):
            return {"renamed": False, "reason": "no_disk_files"}
        if self._fs.system_exists_on_disk(dst_key):
            raise AppError(
                f"Target system folder 'app/systems/{dst_key}' already exists.",
                status_code=409,
                error_code="destination_exists",
            )

        old_pascal = _to_pascal_case(src_key)
        new_pascal = _to_pascal_case(dst_key)
        container_file = self._fs.get_container_file()
        router_file = self._fs.get_v1_router_file()

        paths = [
            *self._fs.get_all_system_paths(src_key),
            *self._fs.get_all_system_paths(dst_key),
            container_file,
            router_file,
        ]

        def _rewrite_identifiers(text: str) -> str:
            text = re.sub(rf"\bapp\.systems\.{re.escape(src_key)}\b", f"app.systems.{dst_key}", text)
            text = re.sub(rf"\bapp\.services\.{re.escape(src_key)}_service\b", f"app.services.{dst_key}_service", text)
            text = re.sub(rf"\bapp\.api\.v1\.{re.escape(src_key)}_routes\b", f"app.api.v1.{dst_key}_routes", text)
            text = text.replace(f"/api/{src_key}", f"/api/{dst_key}")
            text = text.replace(f'prefix="/{src_key}"', f'prefix="/{dst_key}"')
            text = re.sub(rf"\bget_{re.escape(src_key)}_service\b", f"get_{dst_key}_service", text)
            text = re.sub(rf"\b{re.escape(src_key)}_client\b", f"{dst_key}_client", text)
            text = re.sub(rf"\b{re.escape(src_key)}_service\b", f"{dst_key}_service", text)
            text = re.sub(rf"\b{re.escape(src_key)}_router\b", f"{dst_key}_router", text)
            text = re.sub(rf'system_name\s*=\s*"{re.escape(src_key)}"', f'system_name = "{dst_key}"', text)
            text = re.sub(rf"\b{re.escape(old_pascal)}Endpoints\b", f"{new_pascal}Endpoints", text)
            text = re.sub(rf"\b{re.escape(old_pascal)}Client\b", f"{new_pascal}Client", text)
            text = re.sub(rf"\b{re.escape(old_pascal)}Service\b", f"{new_pascal}Service", text)
            text = re.sub(rf"\b{re.escape(old_pascal)}SystemError\b", f"{new_pascal}SystemError", text)
            text = re.sub(rf"\b{re.escape(old_pascal)}ItemResponse\b", f"{new_pascal}ItemResponse", text)
            text = re.sub(rf"\b{re.escape(old_pascal)}SystemTests\b", f"{new_pascal}SystemTests", text)
            return text

        def _op() -> dict[str, Any]:
            # 1. Move directory and files
            self._fs.safe_move(self._fs.get_system_dir(src_key), self._fs.get_system_dir(dst_key))
            self._fs.safe_move(self._fs.get_service_file(src_key), self._fs.get_service_file(dst_key))
            self._fs.safe_move(self._fs.get_routes_file(src_key), self._fs.get_routes_file(dst_key))
            self._fs.safe_move(self._fs.get_test_file(src_key), self._fs.get_test_file(dst_key))

            # 2. Rewrite identifiers inside moved files
            files_to_update: list[Path] = []
            dst_dir = self._fs.get_system_dir(dst_key)
            if dst_dir.is_dir():
                files_to_update.extend(p for p in dst_dir.glob("*.py"))
            for p in (
                self._fs.get_service_file(dst_key),
                self._fs.get_routes_file(dst_key),
                self._fs.get_test_file(dst_key),
                container_file,
                router_file,
            ):
                if p.is_file():
                    files_to_update.append(p)

            for file_path in files_to_update:
                orig = file_path.read_text(encoding="utf-8")
                updated = _rewrite_identifiers(orig)
                if updated != orig:
                    self._fs.atomic_write_text(file_path, updated)

            return {"renamed": True, "old_key": src_key, "new_key": dst_key}

        return self._with_backup_and_rollback(
            f"rename_{src_key}_to_{dst_key}",
            paths,
            _op,
            actor_id=actor_id,
            actor_role=actor_role,
            audit_action="fs.system.rename",
            resource_id=f"{src_key}->{dst_key}",
            audit_details={"old_key": src_key, "new_key": dst_key},
        )

    def delete_system_files(
        self,
        system_key: str,
        *,
        actor_id: str = "system",
        actor_role: str = "admin",
    ) -> dict[str, Any]:
        key = self._fs.validate_system_key(system_key)
        paths = [
            *self._fs.get_all_system_paths(key),
            self._fs.get_container_file(),
            self._fs.get_v1_router_file(),
        ]
        if not any(p.exists() for p in self._fs.get_all_system_paths(key)):
            return {"deleted": False, "reason": "no_disk_files"}

        def _op() -> dict[str, Any]:
            res = self._codegen.apply_to_workspace("remove-system", system_key=key)
            if not res["success"]:
                raise AppError(
                    res["stderr"] or res["stdout"] or "Failed to remove system files.",
                    status_code=500,
                    error_code="codegen_remove_failed",
                )
            return {"deleted": True, "stdout": res["stdout"]}

        return self._with_backup_and_rollback(
            f"delete_{key}",
            paths,
            _op,
            actor_id=actor_id,
            actor_role=actor_role,
            audit_action="fs.system.delete",
            resource_id=key,
        )

    # ------------------------------------------------------------------
    # Endpoint-level operations (preserving unrelated endpoints/custom code)
    # ------------------------------------------------------------------

    def add_endpoint_files(
        self,
        system_key: str,
        *,
        endpoint_name: str,
        path: str,
        method: str = "GET",
        description: str = "",
        timeout_seconds: float = 30.0,
        auth_required: bool = False,
        parameters: list[dict[str, Any]] | dict[str, Any] | None = None,
        actor_id: str = "system",
        actor_role: str = "admin",
    ) -> dict[str, Any]:
        key = self._fs.validate_system_key(system_key)
        if not self._fs.system_exists_on_disk(key):
            return {"generated": False, "reason": "no_disk_files"}
        http_method = method.upper()
        if http_method not in {"GET", "POST"}:
            return {"generated": False, "reason": f"cli_unsupported_method_{http_method.lower()}"}

        sys_dir = self._fs.get_system_dir(key)
        routes_file = self._fs.get_routes_file(key)
        paths = [
            sys_dir,
            self._fs.get_service_file(key),
            routes_file,
        ]
        subpath = _normalize_subpath(key, path)
        param_list = parameters if isinstance(parameters, list) else []

        def _op() -> dict[str, Any]:
            res = self._codegen.apply_to_workspace(
                "add-endpoint",
                system_key=key,
                endpoint_name=endpoint_name,
                path=subpath,
                method=http_method,
                parameters=param_list,
            )
            if not res["success"]:
                raise AppError(
                    res["stderr"] or res["stdout"] or "Failed to execute extend.cmd add-endpoint.",
                    status_code=400,
                    error_code="codegen_failed",
                )
            _validate_python_files(paths)
            return {
                "generated": True,
                "command": res.get("command", ""),
                "returncode": res.get("returncode", 0),
                "stdout": res.get("stdout", ""),
                "stderr": res.get("stderr", ""),
            }

        return self._with_backup_and_rollback(
            f"add_ep_{key}_{endpoint_name}",
            paths,
            _op,
            actor_id=actor_id,
            actor_role=actor_role,
            audit_action="fs.endpoint.create",
            resource_id=f"{key}.{endpoint_name}",
            audit_details={"method": http_method, "path": subpath},
        )

    def update_endpoint_files(
        self,
        system_key: str,
        *,
        old_name: str,
        old_method: str,
        old_path: str,
        new_name: str,
        new_method: str,
        new_path: str,
        parameters: list[dict[str, Any]] | None = None,
        actor_id: str = "system",
        actor_role: str = "admin",
    ) -> dict[str, Any]:
        key = self._fs.validate_system_key(system_key)
        if not self._fs.system_exists_on_disk(key):
            return {"updated": False, "reason": "no_disk_files"}

        ep_file = self._fs.get_system_dir(key) / "endpoints.py"
        schemas_file = self._fs.get_system_dir(key) / "schemas.py"
        client_file = self._fs.get_system_dir(key) / "client.py"
        svc_file = self._fs.get_service_file(key)
        routes_file = self._fs.get_routes_file(key)
        targets = [p for p in (ep_file, schemas_file, client_file, svc_file, routes_file) if p.is_file()]

        old_const_candidates = [old_name.upper(), f"{old_method.upper()}_{old_name.upper()}"]
        old_const = old_const_candidates[0]
        new_const = new_name.upper()
        old_sub = _normalize_subpath(key, old_path)
        new_sub = _normalize_subpath(key, new_path)
        old_fn = f"{old_method.lower()}_{old_name}"
        new_fn = f"{new_method.lower()}_{new_name}"

        py_type_hints: dict[str, str] = {
            "string": "str",
            "integer": "int",
            "number": "float",
            "boolean": "bool",
            "date": "str",
            "datetime": "str",
            "array": "list[Any]",
            "object": "dict[str, Any]",
        }

        def _op() -> dict[str, Any]:
            matched_old_const = old_const
            # 1. Update endpoints.py constant & path
            if ep_file.is_file():
                text = ep_file.read_text(encoding="utf-8")
                for candidate in old_const_candidates:
                    pattern = re.compile(
                        rf'^(\s*){re.escape(candidate)}\s*=\s*f"\{{BASE\}}[^"]*"',
                        re.MULTILINE,
                    )
                    if pattern.search(text):
                        matched_old_const = candidate
                        text = pattern.sub(rf'\g<1>{new_const} = f"{{BASE}}{new_sub}"', text, count=1)
                        self._fs.atomic_write_text(ep_file, text)
                        break

            # 2. Update client.py & service.py references
            for code_file in (client_file, svc_file):
                if not code_file.is_file():
                    continue
                text = code_file.read_text(encoding="utf-8")
                updated = re.sub(rf"\b{re.escape(matched_old_const)}\b", new_const, text)
                updated = re.sub(rf"\b{re.escape(old_fn)}\b", new_fn, updated)
                if old_method.upper() != new_method.upper() and code_file == client_file:
                    old_helper = "_get" if old_method.upper() == "GET" else "_post"
                    new_helper = "_get" if new_method.upper() == "GET" else "_post"
                    updated = re.sub(
                        rf"(async def {re.escape(new_fn)}\([\s\S]*?return await self\.){re.escape(old_helper)}\(",
                        rf"\g<1>{new_helper}(",
                        updated,
                        count=1,
                    )
                if updated != text:
                    self._fs.atomic_write_text(code_file, updated)

            # 3. Update route decorator & handler in routes.py
            if routes_file.is_file():
                text = routes_file.read_text(encoding="utf-8")
                route_pat = re.compile(
                    rf'(@router\.){re.escape(old_method.lower())}\("{re.escape(old_sub)}"\)(\s*\nasync def ){re.escape(old_fn)}\(([\s\S]*?return await service\.){re.escape(old_fn)}\(',
                    re.MULTILINE,
                )
                if route_pat.search(text):
                    text = route_pat.sub(
                        rf'\g<1>{new_method.lower()}("{new_sub}")\g<2>{new_fn}(\g<3>{new_fn}(',
                        text,
                        count=1,
                    )
                    self._fs.atomic_write_text(routes_file, text)

            # 4. If parameters list was updated, rewrite ONLY the target function signatures
            #    in client.py, <key>_service.py, and <key>_routes.py (preserving all other functions).
            if parameters is not None:
                ep_pascal = _to_pascal_case(new_name)
                req_schema_name = f"{ep_pascal}Request"
                resp_schema_name = f"{ep_pascal}Response"
                path_params = [p for p in parameters if p.get("location") == "path"]
                query_params = [p for p in parameters if p.get("location") == "query"]
                body_params = [p for p in parameters if p.get("location") == "body"]

                sig_parts: list[str] = []
                fwd_parts: list[str] = []
                for p in parameters:
                    p_name = p["name"]
                    py_t = py_type_hints.get(p.get("type", "string"), "str")
                    default_val = p.get("default", None)
                    if p.get("required") and default_val is None:
                        sig_parts.append(f"        {p_name}: {py_t},")
                    elif default_val is not None:
                        sig_parts.append(f"        {p_name}: {py_t} = {repr(default_val)},")
                    else:
                        sig_parts.append(f"        {p_name}: {py_t} | None = None,")
                    fwd_parts.append(f"            {p_name}={p_name},")
                sig_block = ("\n".join(sig_parts) + "\n") if sig_parts else ""
                fwd_block = ("\n".join(fwd_parts) + "\n") if fwd_parts else ""

                # 4a. schemas.py: ensure request model exists when body params exist
                if body_params and schemas_file.is_file():
                    s_text = schemas_file.read_text(encoding="utf-8")
                    if f"class {req_schema_name}" not in s_text:
                        fields = []
                        for p in body_params:
                            py_t = py_type_hints.get(p.get("type", "string"), "str")
                            dval = p.get("default", None)
                            if p.get("required") and dval is None:
                                fields.append(f"    {p['name']}: {py_t}")
                            elif dval is not None:
                                fields.append(f"    {p['name']}: {py_t} = {repr(dval)}")
                            else:
                                fields.append(f"    {p['name']}: {py_t} | None = None")
                        addition = f"\n\n\nclass {req_schema_name}(DotNetModel):\n" + "\n".join(fields) + "\n"
                        if "from typing import Any" not in s_text and ("list[Any]" in addition or "dict[str, Any]" in addition):
                            s_text = "from typing import Any\n" + s_text
                        self._fs.atomic_write_text(schemas_file, s_text.rstrip() + addition)

                # 4b. client.py: replace target method block
                if client_file.is_file():
                    c_text = client_file.read_text(encoding="utf-8")
                    ep_cls_m = re.search(rf"from app\.systems\.{re.escape(key)}\.endpoints import (\w+)", c_text)
                    ep_cls = ep_cls_m.group(1) if ep_cls_m else f"{_to_pascal_case(key)}Endpoints"
                    helper = "_get" if new_method.upper() == "GET" else "_post"
                    path_expr = f"{ep_cls}.{new_const}"
                    if path_params:
                        fmt_args = ", ".join(f"{p['name']}={p['name']}" for p in path_params)
                        path_expr = f"{ep_cls}.{new_const}.format({fmt_args})"
                    extra = ""
                    if query_params:
                        q_dict = ", ".join(f'"{p["name"]}": {p["name"]}' for p in query_params)
                        extra += f"            params={{k: v for k, v in {{{q_dict}}}.items() if v is not None}},\n"
                    if body_params:
                        b_dict = ", ".join(f'"{p["name"]}": {p["name"]}' for p in body_params)
                        extra += f"            json_body={{k: v for k, v in {{{b_dict}}}.items() if v is not None}},\n"
                    new_client_block = (
                        f"    async def {new_fn}(\n"
                        f"        self,\n"
                        f"        *,\n"
                        f"{sig_block}"
                        f"        access_token: str | None = None,\n"
                        f'        response_language: str = "en",\n'
                        f"    ) -> dict[str, Any]:\n"
                        f"        return await self.{helper}(\n"
                        f"            {path_expr},\n"
                        f"{extra}"
                        f"            access_token=access_token,\n"
                        f"            response_language=response_language,\n"
                        f"        )\n"
                    )
                    method_pat = re.compile(
                        rf"^    async def {re.escape(new_fn)}\([\s\S]*?(?=\n    async def |\Z)",
                        re.MULTILINE,
                    )
                    if method_pat.search(c_text):
                        c_text = method_pat.sub(new_client_block.rstrip(), c_text, count=1) + "\n"
                        self._fs.atomic_write_text(client_file, c_text)

                # 4c. <key>_service.py: replace target method block
                if svc_file.is_file():
                    sv_text = svc_file.read_text(encoding="utf-8")
                    new_svc_block = (
                        f"    async def {new_fn}(\n"
                        f"        self,\n"
                        f"        *,\n"
                        f"{sig_block}"
                        f"        access_token: str | None = None,\n"
                        f'        response_language: str = "en",\n'
                        f"    ) -> dict[str, Any]:\n"
                        f"        data = await self._client.{new_fn}(\n"
                        f"{fwd_block}"
                        f"            access_token=access_token,\n"
                        f"            response_language=response_language,\n"
                        f"        )\n"
                        f"        return validate_dict({resp_schema_name}, data)\n"
                    )
                    sv_pat = re.compile(
                        rf"^    async def {re.escape(new_fn)}\([\s\S]*?(?=\n    async def |\Z)",
                        re.MULTILINE,
                    )
                    if sv_pat.search(sv_text):
                        sv_text = sv_pat.sub(new_svc_block.rstrip(), sv_text, count=1) + "\n"
                        self._fs.atomic_write_text(svc_file, sv_text)

                # 4d. <key>_routes.py: replace target route handler block
                if routes_file.is_file():
                    r_text = routes_file.read_text(encoding="utf-8")
                    dep_fn = f"get_{key}_service"
                    svc_cls = f"{_to_pascal_case(key)}Service"
                    route_params: list[str] = []
                    call_args: list[str] = []
                    needs_query = False
                    for p in path_params:
                        py_t = py_type_hints.get(p.get("type", "string"), "str")
                        route_params.append(f"    {p['name']}: {py_t},")
                        call_args.append(f"        {p['name']}={p['name']},")
                    for p in query_params:
                        py_t = py_type_hints.get(p.get("type", "string"), "str")
                        needs_query = True
                        dval = p.get("default", None)
                        if p.get("required") and dval is None:
                            route_params.append(f"    {p['name']}: {py_t} = Query(...),")
                        elif dval is not None:
                            route_params.append(f"    {p['name']}: {py_t} = Query(default={repr(dval)}),")
                        else:
                            route_params.append(f"    {p['name']}: {py_t} | None = Query(default=None),")
                        call_args.append(f"        {p['name']}={p['name']},")
                    if body_params:
                        route_params.append(f"    payload: {req_schema_name},")
                        for p in body_params:
                            call_args.append(f"        {p['name']}=payload.{p['name']},")
                        if req_schema_name not in r_text:
                            r_text = f"from app.systems.{key}.schemas import {req_schema_name}\n" + r_text
                    if needs_query and "Query" not in r_text:
                        r_text = re.sub(
                            r"(from fastapi import [^\n]+)",
                            r"\1, Query",
                            r_text,
                            count=1,
                        )
                    r_sig = ("\n".join(route_params) + "\n") if route_params else ""
                    r_call = ("\n".join(call_args) + "\n") if call_args else ""
                    new_route_block = (
                        f'@router.{new_method.lower()}("{new_sub}")\n'
                        f"async def {new_fn}(\n"
                        f"{r_sig}"
                        f"    service: {svc_cls} = Depends({dep_fn}),\n"
                        f"):\n"
                        f"    return await service.{new_fn}(\n"
                        f"{r_call}"
                        f"    )\n"
                    )
                    rt_pat = re.compile(
                        rf'^@router\.\w+\("[^"]*"\)\s*\nasync def {re.escape(new_fn)}\([\s\S]*?(?=\n@router\.|\Z)',
                        re.MULTILINE,
                    )
                    if rt_pat.search(r_text):
                        r_text = rt_pat.sub(new_route_block.rstrip(), r_text, count=1) + "\n"
                        self._fs.atomic_write_text(routes_file, r_text)

                _validate_python_files(targets)

            return {"updated": True}

        return self._with_backup_and_rollback(
            f"upd_ep_{key}_{old_name}",
            targets,
            _op,
            actor_id=actor_id,
            actor_role=actor_role,
            audit_action="fs.endpoint.update",
            resource_id=f"{key}.{new_name}",
            audit_details={"old_path": old_path, "new_path": new_path},
        )

    def delete_endpoint_files(
        self,
        system_key: str,
        *,
        endpoint_name: str,
        method: str,
        path: str,
        actor_id: str = "system",
        actor_role: str = "admin",
    ) -> dict[str, Any]:
        key = self._fs.validate_system_key(system_key)
        if not self._fs.system_exists_on_disk(key):
            return {"deleted": False, "reason": "no_disk_files"}

        ep_file = self._fs.get_system_dir(key) / "endpoints.py"
        client_file = self._fs.get_system_dir(key) / "client.py"
        svc_file = self._fs.get_service_file(key)
        routes_file = self._fs.get_routes_file(key)
        targets = [p for p in (ep_file, client_file, svc_file, routes_file) if p.is_file()]

        ep_const = endpoint_name.upper()
        subpath = _normalize_subpath(key, path)
        fn_name = f"{method.lower()}_{endpoint_name}"

        def _op() -> dict[str, Any]:
            if ep_file.is_file():
                text = ep_file.read_text(encoding="utf-8")
                updated = re.sub(rf"^\s*{re.escape(ep_const)}\s*=.*\n?", "", text, flags=re.MULTILINE)
                if updated != text:
                    self._fs.atomic_write_text(ep_file, updated)

            for code_file in (client_file, svc_file):
                if not code_file.is_file():
                    continue
                text = code_file.read_text(encoding="utf-8")
                # Remove only the target async method block, preserving all other methods
                method_pat = re.compile(
                    rf"\n*\s*async def {re.escape(fn_name)}\([\s\S]*?(?=\n\s*async def |\Z)",
                    re.MULTILINE,
                )
                updated = method_pat.sub("", text, count=1).rstrip() + "\n"
                if updated != text:
                    self._fs.atomic_write_text(code_file, updated)

            if routes_file.is_file():
                text = routes_file.read_text(encoding="utf-8")
                route_pat = re.compile(
                    rf'\n*@router\.{re.escape(method.lower())}\("{re.escape(subpath)}"\)\s*\nasync def {re.escape(fn_name)}\([\s\S]*?(?=\n@router\.|\Z)',
                    re.MULTILINE,
                )
                updated = route_pat.sub("", text, count=1).rstrip() + "\n"
                if updated != text:
                    self._fs.atomic_write_text(routes_file, updated)

            return {"deleted": True}

        return self._with_backup_and_rollback(
            f"del_ep_{key}_{endpoint_name}",
            targets,
            _op,
            actor_id=actor_id,
            actor_role=actor_role,
            audit_action="fs.endpoint.delete",
            resource_id=f"{key}.{endpoint_name}",
        )
