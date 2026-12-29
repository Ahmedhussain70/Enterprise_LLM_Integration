from __future__ import annotations

import os
import re
import shutil
import tempfile
from pathlib import Path

from app.core.exceptions import AppError

_SAFE_KEY_RE = re.compile(r"^[a-z][a-z0-9_]{1,48}$")


class SystemFilesystemService:
    """
    Safe, path-traversal-proof filesystem operations restricted strictly to
    designated project directories (app/systems/<key>, app/services, app/api/v1, tests).
    """

    def __init__(self, project_root: Path | None = None) -> None:
        self._root = (project_root or Path(__file__).resolve().parents[3]).resolve()
        self._systems_root = (self._root / "app" / "systems").resolve()
        self._services_root = (self._root / "app" / "services").resolve()
        self._routes_root = (self._root / "app" / "api" / "v1").resolve()
        self._tests_root = (self._root / "tests").resolve()
        self._core_root = (self._root / "app" / "core").resolve()

    @property
    def project_root(self) -> Path:
        return self._root

    def validate_system_key(self, system_key: str) -> str:
        cleaned = (system_key or "").strip().lower()
        if not _SAFE_KEY_RE.match(cleaned) or cleaned == "base":
            raise AppError(
                f"Invalid or protected system key: {system_key!r}",
                status_code=400,
                error_code="invalid_system_key",
            )
        return cleaned

    def _ensure_within(self, target: Path, allowed_parent: Path) -> Path:
        resolved = target.resolve()
        try:
            resolved.relative_to(allowed_parent)
        except ValueError as exc:
            raise AppError(
                "Filesystem operation blocked: path escapes designated directory.",
                status_code=400,
                error_code="path_traversal_blocked",
            ) from exc
        if ".." in target.parts:
            raise AppError(
                "Filesystem operation blocked: '..' segments are not allowed.",
                status_code=400,
                error_code="path_traversal_blocked",
            )
        return resolved

    def get_system_dir(self, system_key: str) -> Path:
        key = self.validate_system_key(system_key)
        return self._ensure_within(self._systems_root / key, self._systems_root)

    def get_service_file(self, system_key: str) -> Path:
        key = self.validate_system_key(system_key)
        return self._ensure_within(self._services_root / f"{key}_service.py", self._services_root)

    def get_routes_file(self, system_key: str) -> Path:
        key = self.validate_system_key(system_key)
        return self._ensure_within(self._routes_root / f"{key}_routes.py", self._routes_root)

    def get_test_file(self, system_key: str) -> Path:
        key = self.validate_system_key(system_key)
        return self._ensure_within(self._tests_root / f"test_system_{key}.py", self._tests_root)

    def get_container_file(self) -> Path:
        for candidate in ("app_container.py", "AppContainer.py", "dependencies.py"):
            p = self._core_root / candidate
            if p.exists():
                return self._ensure_within(p, self._core_root)
        raise AppError("DI container file not found.", status_code=500, error_code="container_missing")

    def get_v1_router_file(self) -> Path:
        return self._ensure_within(self._routes_root / "router.py", self._routes_root)

    def get_all_system_paths(self, system_key: str) -> list[Path]:
        """Return all filesystem paths owned by a system (excluding shared wiring files)."""
        return [
            self.get_system_dir(system_key),
            self.get_service_file(system_key),
            self.get_routes_file(system_key),
            self.get_test_file(system_key),
        ]

    def system_exists_on_disk(self, system_key: str) -> bool:
        return self.get_system_dir(system_key).is_dir()

    def atomic_write_text(self, path: Path, content: str) -> None:
        """Write text atomically using a temporary file in the same directory."""
        allowed_parents = (
            self._systems_root,
            self._services_root,
            self._routes_root,
            self._tests_root,
            self._core_root,
        )
        if not any(self._is_within(path, parent) for parent in allowed_parents):
            raise AppError(
                "Write blocked: target outside designated directories.",
                status_code=400,
                error_code="path_traversal_blocked",
            )
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=".tmp_", dir=str(path.parent))
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(content)
            os.replace(str(tmp_path), str(path))
        except Exception:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            raise

    @staticmethod
    def _is_within(target: Path, parent: Path) -> bool:
        try:
            target.resolve().relative_to(parent.resolve())
            return True
        except ValueError:
            return False

    def safe_move(self, src: Path, dst: Path) -> None:
        if not src.exists():
            return
        if dst.exists():
            raise AppError(
                f"Destination already exists: {dst.name}",
                status_code=409,
                error_code="destination_exists",
            )
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))

    def safe_delete(self, path: Path) -> None:
        """Delete a system-owned file or directory inside designated roots only."""
        allowed = (self._systems_root, self._services_root, self._routes_root, self._tests_root)
        if not any(self._is_within(path, parent) for parent in allowed):
            raise AppError(
                "Delete blocked: path outside designated system directories.",
                status_code=400,
                error_code="path_traversal_blocked",
            )
        if not path.exists():
            return
        if path.is_dir():
            if path.resolve() == self._systems_root:
                raise AppError("Cannot delete systems root.", status_code=400, error_code="protected_dir")
            shutil.rmtree(path)
        else:
            path.unlink()
