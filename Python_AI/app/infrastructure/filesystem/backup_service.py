from __future__ import annotations

import shutil
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from app.infrastructure.filesystem.filesystem_service import SystemFilesystemService


class SystemBackupService:
    """Creates and restores file/directory backups before mutating or deleting system code."""

    def __init__(
        self,
        fs: SystemFilesystemService,
        backup_root: Path | None = None,
    ) -> None:
        self._fs = fs
        self._backup_root = (
            backup_root or (fs.project_root / "storage" / "backups")
        ).resolve()

    def create_backup(self, label: str, paths: list[Path]) -> Path:
        """Snapshot existing files/directories into an isolated backup folder."""
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        backup_dir = self._backup_root / f"{ts}_{label}_{uuid4().hex[:8]}"
        backup_dir.mkdir(parents=True, exist_ok=True)

        manifest_lines: list[str] = []
        for path in paths:
            rel = path.resolve().relative_to(self._fs.project_root)
            dest = backup_dir / rel
            if path.exists():
                dest.parent.mkdir(parents=True, exist_ok=True)
                if path.is_dir():
                    shutil.copytree(path, dest, dirs_exist_ok=True)
                else:
                    shutil.copy2(path, dest)
                manifest_lines.append(f"EXISTS|{rel.as_posix()}")
            else:
                manifest_lines.append(f"ABSENT|{rel.as_posix()}")

        (backup_dir / ".manifest").write_text("\n".join(manifest_lines), encoding="utf-8")
        return backup_dir

    def restore_backup(self, backup_dir: Path) -> None:
        """Restore files and remove newly created artifacts from a backup manifest."""
        manifest_path = backup_dir / ".manifest"
        if not manifest_path.is_file():
            return
        for line in manifest_path.read_text(encoding="utf-8").splitlines():
            if "|" not in line:
                continue
            state, rel_posix = line.split("|", 1)
            target = self._fs.project_root / rel_posix
            backed_up = backup_dir / rel_posix

            if state == "ABSENT":
                if target.exists():
                    if target.is_dir():
                        shutil.rmtree(target)
                    else:
                        target.unlink()
            elif state == "EXISTS" and backed_up.exists():
                if target.exists():
                    if target.is_dir():
                        shutil.rmtree(target)
                    else:
                        target.unlink()
                target.parent.mkdir(parents=True, exist_ok=True)
                if backed_up.is_dir():
                    shutil.copytree(backed_up, target, dirs_exist_ok=True)
                else:
                    shutil.copy2(backed_up, target)

    def cleanup_backup(self, backup_dir: Path) -> None:
        if backup_dir.exists():
            shutil.rmtree(backup_dir, ignore_errors=True)
