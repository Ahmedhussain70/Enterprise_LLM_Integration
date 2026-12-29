from __future__ import annotations

import importlib
import importlib.util
import logging
import sys
from pathlib import Path
from typing import Any

from fastapi import APIRouter, FastAPI

logger = logging.getLogger(__name__)

# Built-in routers already explicitly mounted in app/api/v1/router.py
BUILTIN_ROUTE_MODULES: frozenset[str] = frozenset(
    {
        "health_routes",
        "auth_routes",
        "ai_routes",
        "accounting_routes",
        "inventory_routes",
        "orders_routes",
    }
)

_API_V1_DIR = Path(__file__).resolve().parent


def _load_router_from_module(
    module_name: str,
    file_path: Path | None = None,
    *,
    force_reload: bool = False,
) -> APIRouter:
    """Import (or reload) a route module and return its FastAPI APIRouter."""
    if force_reload and module_name in sys.modules:
        importlib.invalidate_caches()
        mod = importlib.reload(sys.modules[module_name])
    elif file_path is not None and not module_name.startswith("app.api.v1."):
        spec = importlib.util.spec_from_file_location(module_name, file_path)
        if spec is None or spec.loader is None:
            raise ImportError(f"Cannot load module spec from {file_path}")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = mod
        spec.loader.exec_module(mod)
    else:
        importlib.invalidate_caches()
        mod = importlib.import_module(module_name)

    router = getattr(mod, "router", None)
    if not isinstance(router, APIRouter):
        raise TypeError(f"Module '{module_name}' does not export a FastAPI APIRouter named 'router'.")
    return router


def _existing_route_keys(app_or_router: FastAPI | APIRouter) -> set[tuple[str, str]]:
    keys: set[tuple[str, str]] = set()
    for route in getattr(app_or_router, "routes", []):
        path = getattr(route, "path", "")
        methods = getattr(route, "methods", set()) or set()
        for method in methods:
            keys.add((method.upper(), path))
    return keys


def discover_and_mount_dynamic_routers(
    v1_router: APIRouter,
    *,
    api_v1_dir: Path | None = None,
    exclude: set[str] | frozenset[str] | None = None,
) -> dict[str, Any]:
    """
    Scan app/api/v1/*_routes.py and mount any valid non-built-in system routers.
    Invalid or broken modules are safely skipped and logged so startup never crashes.
    """
    target_dir = api_v1_dir or _API_V1_DIR
    excluded = set(BUILTIN_ROUTE_MODULES) | set(exclude or ())
    status: dict[str, Any] = {"loaded": [], "skipped": [], "failed": {}}

    if not target_dir.is_dir():
        return status

    existing_route_keys = _existing_route_keys(v1_router)
    mounted_prefixes: set[str] = set(getattr(v1_router, "_dynamic_mounted_prefixes", ()))
    mounted_prefixes.update(
        getattr(route, "path", "") for route in getattr(v1_router, "routes", [])
    )

    for file_path in sorted(target_dir.glob("*_routes.py")):
        stem = file_path.stem
        if stem in excluded or stem.startswith("_"):
            status["skipped"].append(stem)
            continue

        system_key = stem[: -len("_routes")]
        prefix = f"/{system_key}"
        if any(p == prefix or p.startswith(prefix + "/") for p in mounted_prefixes):
            status["skipped"].append(stem)
            continue

        module_name = (
            f"app.api.v1.{stem}"
            if target_dir == _API_V1_DIR
            else f"_dynamic_sys_routes_{stem}"
        )
        try:
            router = _load_router_from_module(
                module_name,
                file_path=None if target_dir == _API_V1_DIR else file_path,
            )
            has_new = any(
                (m.upper(), f"{prefix}{getattr(r, 'path', '')}") not in existing_route_keys
                for r in router.routes
                for m in (getattr(r, "methods", set()) or set())
            )
            if not has_new:
                status["skipped"].append(stem)
                continue
            v1_router.include_router(router, prefix=prefix)
            mounted_prefixes.add(prefix)
            setattr(v1_router, "_dynamic_mounted_prefixes", set(mounted_prefixes))
            for r in router.routes:
                for m in (getattr(r, "methods", set()) or set()):
                    existing_route_keys.add((m.upper(), f"{prefix}{getattr(r, 'path', '')}"))
            status["loaded"].append(system_key)
            logger.info("Dynamically mounted system router '%s' at prefix '%s'", system_key, prefix)
        except Exception as exc:
            status["failed"][system_key] = f"{type(exc).__name__}: {exc}"
            logger.warning(
                "Skipping invalid dynamic system router '%s' (%s): %s",
                system_key,
                file_path.name,
                exc,
            )

    return status


def register_system_router_on_app(
    app: FastAPI,
    system_key: str,
    *,
    api_v1_dir: Path | None = None,
) -> dict[str, Any]:
    """
    Dynamically mount or refresh a single system's FastAPI router on a running app
    at /api/v1/<system_key>, preventing duplicate route registrations.
    """
    target_dir = api_v1_dir or _API_V1_DIR
    if f"{system_key}_routes" in BUILTIN_ROUTE_MODULES:
        return {
            "registered": is_system_router_registered(app, system_key),
            "system_key": system_key,
            "reason": "builtin_already_mounted",
        }
    route_file = target_dir / f"{system_key}_routes.py"
    if not route_file.is_file():
        return {"registered": False, "reason": "route_file_missing", "system_key": system_key}

    prefix = f"/api/v1/{system_key}"
    module_name = f"app.api.v1.{system_key}_routes" if target_dir == _API_V1_DIR else f"dynamic_routes_{system_key}"
    try:
        router = _load_router_from_module(
            module_name,
            file_path=None if target_dir == _API_V1_DIR else route_file,
            force_reload=True,
        )
    except Exception as exc:
        logger.warning("Failed to dynamically load router for '%s': %s", system_key, exc)
        return {
            "registered": False,
            "system_key": system_key,
            "error": f"{type(exc).__name__}: {exc}",
        }

    existing_keys = _existing_route_keys(app)
    new_routes = [
        route
        for route in router.routes
        if any(
            (m.upper(), f"{prefix}{getattr(route, 'path', '')}") not in existing_keys
            for m in (getattr(route, "methods", set()) or set())
        )
    ]

    if new_routes:
        app.include_router(router, prefix=prefix)
        registered: set[str] = set(getattr(app.state, "_dynamic_registered_systems", ()))
        registered.add(system_key)
        app.state._dynamic_registered_systems = registered
        logger.info("Registered %d route(s) dynamically for system '%s'", len(new_routes), system_key)

    return {
        "registered": True,
        "system_key": system_key,
        "prefix": prefix,
        "routes_added": len(new_routes),
    }


def is_system_router_registered(app: FastAPI | None, system_key: str) -> bool:
    """Return True if any route under /api/v1/<system_key> is registered on the app."""
    if app is None:
        return False
    registered: set[str] = set(getattr(app.state, "_dynamic_registered_systems", ()))
    if system_key in registered:
        return True
    prefix = f"/api/v1/{system_key}"

    def _walk(routes: list[Any], parent_prefix: str = "") -> bool:
        for route in routes:
            path = parent_prefix + getattr(route, "path", "")
            if path == prefix or path.startswith(prefix + "/"):
                return True
            sub_router = getattr(route, "original_router", None)
            if sub_router is not None and _walk(
                getattr(sub_router, "routes", []), parent_prefix + getattr(route, "path", "")
            ):
                return True
        return False

    return _walk(getattr(app, "routes", []))
