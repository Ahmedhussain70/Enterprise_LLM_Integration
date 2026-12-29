from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from typing import Any

from app.core.exceptions import AppError

_SAFE_IDENT_RE = re.compile(r"^[a-z][a-z0-9_]{0,48}$")
_SAFE_PATH_RE = re.compile(r"^/[a-zA-Z0-9_/{}-]{1,120}$")


class CodeGeneratorService:
    """
    Controlled wrapper around .agents/skills/extend-systems-and-endpoints/scripts/extend.py
    plus isolated Git branch, diff, test, and rollback operations.
    Never exposes shell execution to the LLM; only accepts validated parameters.
    """

    def __init__(self, project_root: Path | None = None) -> None:
        self._root = project_root or Path(__file__).resolve().parents[3]
        scripts_dir = (
            self._root
            / ".agents"
            / "skills"
            / "extend-systems-and-endpoints"
            / "scripts"
        )
        self._script = scripts_dir / "extend.py"
        self._cmd_script = scripts_dir / "extend.cmd"
        self._exec_lock = threading.Lock()

    def _base_extend_cmd(self) -> list[str]:
        """Use extend.cmd on Windows (single source of truth), falling back to extend.py."""
        if os.name == "nt" and self._cmd_script.is_file():
            return ["cmd.exe", "/c", str(self._cmd_script)]
        if self._script.is_file():
            return [self._python_exe(), str(self._script)]
        raise AppError("Generator script not found.", status_code=500, error_code="generator_missing")

    def _run_cmd(self, args: list[str], *, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
        env = dict(os.environ)
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        kwargs: dict[str, Any] = {
            "cwd": str(cwd or self._root),
            "stdin": subprocess.DEVNULL,
            "capture_output": True,
            "text": True,
            "encoding": "utf-8",
            "errors": "replace",
            "timeout": 60,
            "check": False,
            "env": env,
        }
        if os.name == "nt":
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        return subprocess.run(args, **kwargs)

    def _validate_ident(self, value: str, label: str) -> str:
        cleaned = (value or "").strip().lower()
        if not _SAFE_IDENT_RE.match(cleaned):
            raise AppError(f"Invalid {label}: {value!r}", status_code=400, error_code="invalid_identifier")
        return cleaned

    def _validate_path(self, path: str) -> str:
        cleaned = (path or "").strip()
        if not _SAFE_PATH_RE.match(cleaned) or ".." in cleaned:
            raise AppError(f"Invalid endpoint path: {path!r}", status_code=400, error_code="invalid_path")
        return cleaned

    def _python_exe(self) -> str:
        exe = sys.executable
        if Path(exe).exists():
            return exe
        candidate = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Python" / "Python314" / "python.exe"
        if candidate.exists():
            return str(candidate)
        return "python"

    def preview_action(
        self,
        action: str,
        *,
        system_key: str,
        endpoint_name: str = "",
        path: str = "",
        method: str = "GET",
    ) -> dict[str, Any]:
        """Run extend.py in --dry-run mode to preview generated/modified files."""
        if not self._script.is_file():
            raise AppError("Generator script not found.", status_code=500, error_code="generator_missing")

        sys_key = self._validate_ident(system_key, "system_key")
        cmd = self._base_extend_cmd()

        if action == "add-system":
            cmd.extend(["add-system", sys_key, "--dry-run"])
        elif action == "remove-system":
            cmd.extend(["remove-system", sys_key, "--dry-run"])
        elif action == "add-endpoint":
            ep_name = self._validate_ident(endpoint_name, "endpoint_name")
            ep_path = self._validate_path(path)
            http_method = method.upper()
            if http_method not in {"GET", "POST"}:
                raise AppError(f"Unsupported CLI method: {method!r}", status_code=400, error_code="invalid_method")
            cmd.extend(["add-endpoint", sys_key, ep_name, "--path", ep_path, "--method", http_method, "--dry-run"])
        elif action == "modify-endpoint":
            ep_name = self._validate_ident(endpoint_name, "endpoint_name")
            cmd.extend(["modify-endpoint", sys_key, ep_name, "--dry-run"])
            if path:
                cmd.extend(["--new-path", self._validate_path(path)])
        else:
            raise AppError(f"Unsupported generator action: {action}", status_code=400, error_code="invalid_action")

        proc = self._run_cmd(cmd)
        return {
            "success": proc.returncode == 0,
            "returncode": proc.returncode,
            "stdout": proc.stdout.strip(),
            "stderr": proc.stderr.strip(),
            "command": f"extend.cmd {' '.join(cmd[3:] if os.name == 'nt' and self._cmd_script.is_file() else cmd[2:])}",
        }

    def apply_to_workspace(
        self,
        action: str,
        *,
        system_key: str,
        pascal_name: str = "",
        endpoint_name: str = "",
        path: str = "",
        method: str = "GET",
        parameters: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Execute extend.cmd directly in the project workspace with serialized locking."""
        sys_key = self._validate_ident(system_key, "system_key")
        cmd = self._base_extend_cmd()
        temp_params_path: Path | None = None

        try:
            if action == "add-system":
                cmd.extend(["add-system", sys_key])
                if pascal_name and re.match(r"^[A-Za-z][A-Za-z0-9]{0,48}$", pascal_name.strip()):
                    cmd.extend(["--pascal-name", pascal_name.strip()])
            elif action == "remove-system":
                cmd.extend(["remove-system", sys_key])
            elif action == "add-endpoint":
                ep_name = self._validate_ident(endpoint_name, "endpoint_name")
                ep_path = self._validate_path(path)
                http_method = method.upper()
                if http_method not in {"GET", "POST"}:
                    raise AppError(f"Unsupported CLI method: {method!r}", status_code=400, error_code="invalid_method")
                cmd.extend(["add-endpoint", sys_key, ep_name, "--path", ep_path, "--method", http_method])
                if parameters:
                    with tempfile.NamedTemporaryFile(
                        mode="w", suffix=".json", encoding="utf-8", delete=False
                    ) as tf:
                        json.dump(parameters, tf, ensure_ascii=False)
                        temp_params_path = Path(tf.name)
                    cmd.extend(["--params-file", str(temp_params_path)])
            elif action == "modify-endpoint":
                ep_name = self._validate_ident(endpoint_name, "endpoint_name")
                cmd.extend(["modify-endpoint", sys_key, ep_name])
                if path:
                    cmd.extend(["--new-path", self._validate_path(path)])
            else:
                raise AppError(f"Unsupported generator action: {action}", status_code=400, error_code="invalid_action")

            with self._exec_lock:
                proc = self._run_cmd(cmd)
        finally:
            if temp_params_path is not None:
                try:
                    temp_params_path.unlink(missing_ok=True)
                except OSError:
                    pass

        return {
            "success": proc.returncode == 0,
            "returncode": proc.returncode,
            "stdout": proc.stdout.strip(),
            "stderr": proc.stderr.strip(),
            "command": f"extend.cmd {' '.join(cmd[3:] if os.name == 'nt' and self._cmd_script.is_file() else cmd[2:])}",
        }

    def generate_in_branch(
        self,
        action: str,
        *,
        branch_name: str,
        system_key: str,
        endpoint_name: str = "",
        path: str = "",
        method: str = "GET",
        run_tests: bool = True,
    ) -> dict[str, Any]:
        """
        Execute extend.py on an isolated Git branch, run architecture checks & tests,
        capture a reviewable git diff, and restore the original branch.
        """
        if not re.match(r"^[a-zA-Z0-9/_-]{3,80}$", branch_name):
            raise AppError("Invalid branch name.", status_code=400, error_code="invalid_branch")

        orig_branch_proc = self._run_cmd(["git", "rev-parse", "--abbrev-ref", "HEAD"])
        orig_branch = orig_branch_proc.stdout.strip() or "main"

        status_proc = self._run_cmd(["git", "status", "--porcelain"])
        was_dirty = bool(status_proc.stdout.strip())
        if was_dirty:
            return {
                "success": False,
                "branch": "",
                "diff": "",
                "test_passed": False,
                "error": "Working tree has uncommitted changes; commit or stash before isolated branch codegen.",
            }

        checkout = self._run_cmd(["git", "checkout", "-b", branch_name])
        if checkout.returncode != 0:
            return {
                "success": False,
                "branch": branch_name,
                "diff": "",
                "test_passed": False,
                "error": checkout.stderr.strip() or "Failed to create isolated git branch.",
            }

        try:
            sys_key = self._validate_ident(system_key, "system_key")
            cmd = [self._python_exe(), str(self._script)]
            if action == "add-system":
                cmd.extend(["add-system", sys_key])
            elif action == "add-endpoint":
                cmd.extend([
                    "add-endpoint",
                    sys_key,
                    self._validate_ident(endpoint_name, "endpoint_name"),
                    "--path",
                    self._validate_path(path),
                    "--method",
                    method.upper(),
                ])
            elif action == "modify-endpoint":
                cmd.extend(["modify-endpoint", sys_key, self._validate_ident(endpoint_name, "endpoint_name")])
                if path:
                    cmd.extend(["--new-path", self._validate_path(path)])
            else:
                raise AppError(f"Unsupported generator action: {action}", status_code=400, error_code="invalid_action")

            gen_proc = self._run_cmd(cmd)
            if gen_proc.returncode != 0:
                return {
                    "success": False,
                    "branch": branch_name,
                    "diff": "",
                    "test_passed": False,
                    "error": gen_proc.stderr.strip() or gen_proc.stdout.strip(),
                }

            self._run_cmd(["git", "add", "-A"])
            diff_proc = self._run_cmd(["git", "diff", "--cached"])
            diff_text = diff_proc.stdout

            test_passed = True
            test_output = ""
            if run_tests:
                test_proc = self._run_cmd([
                    self._python_exe(),
                    "-m",
                    "unittest",
                    "tests.test_conversation_and_cache",
                    "tests.test_architecture",
                ])
                test_passed = test_proc.returncode == 0
                test_output = (test_proc.stdout + "\n" + test_proc.stderr).strip()

            self._run_cmd(["git", "commit", "-m", f"codegen: {action} {system_key}"])
            return {
                "success": test_passed,
                "branch": branch_name,
                "diff": diff_text,
                "test_passed": test_passed,
                "test_output": test_output,
                "stdout": gen_proc.stdout.strip(),
            }
        finally:
            self._run_cmd(["git", "checkout", orig_branch])
