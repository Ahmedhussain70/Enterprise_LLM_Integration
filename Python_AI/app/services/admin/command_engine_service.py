from __future__ import annotations

import asyncio
import json
from typing import Any

from app.core.exceptions import AppError
from app.infrastructure.codegen.generator import CodeGeneratorService
from app.infrastructure.database.platform_db import PlatformDatabase, utc_now_iso
from app.services.admin.audit_service import AuditService
from app.services.admin.endpoint_management_service import EndpointManagementService
from app.services.admin.schemas import (
    ApprovalDecisionRequest,
    CommandSubmitRequest,
    EndpointCreateRequest,
    EndpointUpdateRequest,
    SkillCreateRequest,
    SkillUpdateRequest,
    SystemCreateRequest,
    SystemUpdateRequest,
    ToolCreateRequest,
    ToolUpdateRequest,
)
from app.services.admin.skill_management_service import SkillManagementService
from app.services.admin.system_registry_service import SystemRegistryService
from app.services.admin.dynamic_tool_service import DynamicToolService

_SUPPORTED_COMMANDS = frozenset({
    "add_system",
    "modify_system",
    "delete_system",
    "add_endpoint",
    "modify_endpoint",
    "delete_endpoint",
    "create_skill",
    "update_skill",
    "delete_skill",
    "register_tool",
    "update_tool",
    "delete_tool",
    "codegen_add_system",
    "codegen_add_endpoint",
    "codegen_modify_endpoint",
})


class CommandEngineService:
    """
    Controlled Command/Workflow Engine:
    Dashboard Action -> Command Registry -> Validation -> Execution -> Testing -> Approval -> Publishing
    """

    def __init__(
        self,
        *,
        db: PlatformDatabase,
        systems: SystemRegistryService,
        endpoints: EndpointManagementService,
        skills: SkillManagementService,
        tools: DynamicToolService,
        codegen: CodeGeneratorService,
        audit: AuditService,
    ) -> None:
        self._db = db
        self._systems = systems
        self._endpoints = endpoints
        self._skills = skills
        self._tools = tools
        self._codegen = codegen
        self._audit = audit
        self._background_tasks: set[asyncio.Task[Any]] = set()

    def list_commands(self) -> list[str]:
        return sorted(_SUPPORTED_COMMANDS)

    def list_jobs(self, *, status_filter: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        if status_filter:
            return self._db.fetch_all(
                "SELECT * FROM execution_jobs WHERE status = ? ORDER BY id DESC LIMIT ?",
                (status_filter.upper(), max(1, min(limit, 500))),
            )
        return self._db.fetch_all(
            "SELECT * FROM execution_jobs ORDER BY id DESC LIMIT ?",
            (max(1, min(limit, 500)),),
        )

    def get_job(self, job_id: int) -> dict[str, Any]:
        row = self._db.fetch_one("SELECT * FROM execution_jobs WHERE id = ?", (job_id,))
        if not row:
            raise AppError("Execution job not found.", status_code=404, error_code="job_not_found")
        approvals = self._db.fetch_all(
            "SELECT * FROM approval_records WHERE job_id = ? ORDER BY id DESC", (job_id,)
        )
        return {**row, "approvals": approvals}

    def _update_job(self, job_id: int, **fields: Any) -> None:
        if not fields:
            return
        cols = ", ".join(f"{k} = ?" for k in fields)
        vals = tuple(fields.values()) + (job_id,)
        self._db.execute_update(f"UPDATE execution_jobs SET {cols} WHERE id = ?", vals)

    def _validate_command(self, req: CommandSubmitRequest) -> dict[str, Any]:
        cmd = req.command_type
        p = req.payload
        if cmd not in _SUPPORTED_COMMANDS:
            raise AppError(f"Unknown command '{cmd}'.", status_code=400, error_code="unknown_command")

        if cmd == "delete_system" and "system_id" in p:
            dep = self._systems.check_dependencies(int(p["system_id"]))
            return {"valid": True, "dependencies": dep["dependencies"]}
        if cmd == "delete_endpoint" and "endpoint_id" in p:
            dep = self._endpoints.check_dependencies(int(p["endpoint_id"]))
            return {"valid": True, "dependencies": dep["dependencies"]}
        if cmd.startswith("codegen_"):
            preview = self._codegen.preview_action(
                cmd.removeprefix("codegen_").replace("_", "-"),
                system_key=str(p.get("system_key") or req.target_system),
                endpoint_name=str(p.get("endpoint_name") or req.target_endpoint),
                path=str(p.get("path") or ""),
                method=str(p.get("method") or "GET"),
            )
            if not preview["success"]:
                raise AppError(
                    preview["stderr"] or "Codegen dry-run validation failed.",
                    status_code=400,
                    error_code="codegen_validation_failed",
                )
            return {"valid": True, "preview": preview["stdout"]}
        return {"valid": True}

    def _execute_command_body(self, job_id: int, req: CommandSubmitRequest, *, actor_id: str, actor_role: str) -> dict[str, Any]:
        cmd = req.command_type
        p = req.payload

        if cmd == "add_system":
            res = self._systems.create_system(SystemCreateRequest(**p), actor_id=actor_id, actor_role=actor_role)
            self._update_job(job_id, rollback_snapshot_json=json.dumps({"action": "delete_system", "system_id": res["id"]}))
            return res
        if cmd == "modify_system":
            sys_id = int(p["system_id"])
            before = self._db.fetch_one("SELECT * FROM systems WHERE id = ?", (sys_id,))
            res = self._systems.update_system(sys_id, SystemUpdateRequest(**p), actor_id=actor_id, actor_role=actor_role)
            self._update_job(job_id, rollback_snapshot_json=json.dumps({"action": "restore_system", "system_id": sys_id, "before": before}))
            return res
        if cmd == "delete_system":
            return self._systems.delete_system(
                int(p["system_id"]),
                confirm_cascade=bool(p.get("confirm_cascade", False)),
                actor_id=actor_id,
                actor_role=actor_role,
            )
        if cmd == "add_endpoint":
            res = self._endpoints.create_endpoint(
                int(p["system_id"]),
                EndpointCreateRequest(**{k: v for k, v in p.items() if k != "system_id"}),
                actor_id=actor_id,
                actor_role=actor_role,
            )
            self._update_job(job_id, rollback_snapshot_json=json.dumps({"action": "delete_endpoint", "endpoint_id": res["id"]}))
            return res
        if cmd == "modify_endpoint":
            ep_id = int(p["endpoint_id"])
            before = self._endpoints.get_endpoint(ep_id)
            res = self._endpoints.update_endpoint(
                ep_id,
                EndpointUpdateRequest(**{k: v for k, v in p.items() if k != "endpoint_id"}),
                actor_id=actor_id,
                actor_role=actor_role,
            )
            self._update_job(job_id, rollback_snapshot_json=json.dumps({"action": "restore_endpoint", "endpoint_id": ep_id, "before": before}))
            return res
        if cmd == "delete_endpoint":
            return self._endpoints.delete_endpoint(
                int(p["endpoint_id"]),
                confirm_cascade=bool(p.get("confirm_cascade", False)),
                actor_id=actor_id,
                actor_role=actor_role,
            )
        if cmd == "create_skill":
            return self._skills.create_skill(SkillCreateRequest(**p), actor_id=actor_id, actor_role=actor_role)
        if cmd == "update_skill":
            skill_id = int(p["skill_id"])
            return self._skills.update_skill(
                skill_id,
                SkillUpdateRequest(**{k: v for k, v in p.items() if k != "skill_id"}),
                actor_id=actor_id,
                actor_role=actor_role,
            )
        if cmd == "delete_skill":
            return self._skills.delete_skill(int(p["skill_id"]), actor_id=actor_id, actor_role=actor_role)
        if cmd == "register_tool":
            return self._tools.create_tool(ToolCreateRequest(**p), actor_id=actor_id, actor_role=actor_role)
        if cmd == "update_tool":
            tool_id = int(p["tool_id"])
            return self._tools.update_tool(
                tool_id,
                ToolUpdateRequest(**{k: v for k, v in p.items() if k != "tool_id"}),
                actor_id=actor_id,
                actor_role=actor_role,
            )
        if cmd == "delete_tool":
            return self._tools.delete_tool(int(p["tool_id"]), actor_id=actor_id, actor_role=actor_role)

        # Source-code generation commands via extend.py on isolated git branch
        action = cmd.removeprefix("codegen_").replace("_", "-")
        branch_name = f"codegen/{req.target_system or 'sys'}-{job_id}"
        gen_res = self._codegen.generate_in_branch(
            action,
            branch_name=branch_name,
            system_key=str(p.get("system_key") or req.target_system),
            endpoint_name=str(p.get("endpoint_name") or req.target_endpoint),
            path=str(p.get("path") or ""),
            method=str(p.get("method") or "GET"),
            run_tests=bool(p.get("run_tests", True)),
        )
        self._update_job(
            job_id,
            git_branch=gen_res.get("branch", ""),
            git_diff=gen_res.get("diff", ""),
            test_result_json=json.dumps({
                "test_passed": gen_res.get("test_passed", False),
                "output": gen_res.get("test_output", ""),
            }),
        )
        if not gen_res.get("success"):
            raise AppError(
                gen_res.get("error") or "Code generation or tests failed.",
                status_code=500,
                error_code="codegen_failed",
            )
        return gen_res

    async def _run_job(self, job_id: int, req: CommandSubmitRequest, *, actor_id: str, actor_role: str) -> None:
        try:
            self._update_job(job_id, status="VALIDATING")
            val_result = self._validate_command(req)
            self._update_job(job_id, validation_result_json=json.dumps(val_result, ensure_ascii=False, default=str))

            if req.command_type.startswith("codegen_") and req.require_approval:
                self._update_job(job_id, status="EXECUTING")
                await asyncio.to_thread(
                    self._execute_command_body, job_id, req, actor_id=actor_id, actor_role=actor_role
                )
                self._update_job(job_id, status="AWAITING_APPROVAL")
                return

            if req.require_approval:
                # Hold config-change execution until approved when approval is explicitly requested
                self._update_job(job_id, status="AWAITING_APPROVAL")
                return

            self._update_job(job_id, status="EXECUTING")
            res = await asyncio.to_thread(
                self._execute_command_body, job_id, req, actor_id=actor_id, actor_role=actor_role
            )
            self._update_job(
                job_id,
                status="COMPLETED",
                test_result_json=json.dumps({"ok": True, "summary": str(type(res).__name__)}),
                completed_at=utc_now_iso(),
            )
        except Exception as exc:
            self._update_job(
                job_id,
                status="FAILED",
                error_message=str(exc),
                completed_at=utc_now_iso(),
            )

    async def submit(
        self,
        req: CommandSubmitRequest,
        *,
        actor_id: str,
        actor_role: str,
    ) -> dict[str, Any]:
        if req.command_type not in _SUPPORTED_COMMANDS:
            raise AppError(f"Unknown command '{req.command_type}'.", status_code=400, error_code="unknown_command")

        job_id = self._db.execute(
            """
            INSERT INTO execution_jobs (
                command_type, target_system, target_endpoint, initiated_by,
                status, payload_json, started_at
            ) VALUES (?, ?, ?, ?, 'PENDING', ?, ?)
            """,
            (
                req.command_type,
                req.target_system,
                req.target_endpoint,
                actor_id,
                json.dumps(req.payload, ensure_ascii=False, default=str),
                utc_now_iso(),
            ),
        )
        self._audit.record_audit(
            actor_id=actor_id,
            actor_role=actor_role,
            action=f"command.submit.{req.command_type}",
            resource_type="execution_job",
            resource_id=str(job_id),
            after=req.model_dump(),
        )

        if req.run_async:
            task = asyncio.create_task(self._run_job(job_id, req, actor_id=actor_id, actor_role=actor_role))
            self._background_tasks.add(task)
            task.add_done_callback(self._background_tasks.discard)
        else:
            await self._run_job(job_id, req, actor_id=actor_id, actor_role=actor_role)

        return self.get_job(job_id)

    async def decide_approval(
        self,
        job_id: int,
        decision_req: ApprovalDecisionRequest,
        *,
        actor_id: str,
        actor_role: str,
    ) -> dict[str, Any]:
        job = self.get_job(job_id)
        if job["status"] != "AWAITING_APPROVAL":
            raise AppError(
                f"Job is in status '{job['status']}', not AWAITING_APPROVAL.",
                status_code=400,
                error_code="invalid_job_state",
            )

        self._db.execute(
            """
            INSERT INTO approval_records (job_id, decision, reviewed_by, comment, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (job_id, decision_req.decision, actor_id, decision_req.comment, utc_now_iso()),
        )

        if decision_req.decision == "REJECTED":
            self._update_job(job_id, status="FAILED", error_message="Rejected by administrator.", completed_at=utc_now_iso())
            self._audit.record_audit(
                actor_id=actor_id,
                actor_role=actor_role,
                action="command.reject",
                resource_type="execution_job",
                resource_id=str(job_id),
                after=decision_req.model_dump(),
            )
            return self.get_job(job_id)

        # APPROVED -> publish/execute if not already executed
        payload = json.loads(job["payload_json"] or "{}")
        req = CommandSubmitRequest(
            command_type=job["command_type"],
            target_system=job["target_system"],
            target_endpoint=job["target_endpoint"],
            payload=payload,
            require_approval=False,
        )
        if not job["command_type"].startswith("codegen_"):
            await asyncio.to_thread(
                self._execute_command_body, job_id, req, actor_id=actor_id, actor_role=actor_role
            )

        self._update_job(job_id, status="COMPLETED", completed_at=utc_now_iso())
        self._audit.record_audit(
            actor_id=actor_id,
            actor_role=actor_role,
            action="command.approve",
            resource_type="execution_job",
            resource_id=str(job_id),
            after=decision_req.model_dump(),
        )
        return self.get_job(job_id)

    def rollback_job(self, job_id: int, *, actor_id: str, actor_role: str) -> dict[str, Any]:
        job = self.get_job(job_id)
        if job["status"] != "COMPLETED":
            raise AppError("Only COMPLETED jobs can be rolled back.", status_code=400, error_code="cannot_rollback")

        snap = json.loads(job.get("rollback_snapshot_json") or "{}")
        action = snap.get("action")
        if action == "delete_system" and snap.get("system_id"):
            self._systems.delete_system(
                int(snap["system_id"]), confirm_cascade=True, actor_id=actor_id, actor_role=actor_role
            )
        elif action == "delete_endpoint" and snap.get("endpoint_id"):
            self._endpoints.delete_endpoint(
                int(snap["endpoint_id"]), confirm_cascade=True, actor_id=actor_id, actor_role=actor_role
            )
        elif action == "restore_endpoint" and snap.get("before"):
            b = snap["before"]
            self._endpoints.update_endpoint(
                int(snap["endpoint_id"]),
                EndpointUpdateRequest(
                    name=b["name"],
                    method=b["method"],
                    path=b["path"],
                    description=b["description"],
                    timeout_seconds=b["timeout_seconds"],
                    is_enabled=bool(b["is_enabled"]),
                    delete_permitted=bool(b["delete_permitted"]),
                ),
                actor_id=actor_id,
                actor_role=actor_role,
            )
        elif action == "restore_system" and snap.get("before"):
            b = snap["before"]
            self._systems.update_system(
                int(snap["system_id"]),
                SystemUpdateRequest(
                    name=b["name"],
                    description=b["description"],
                    base_url=b["base_url"],
                    auth_scheme=b["auth_scheme"],
                    auth_env_var=b["auth_env_var"],
                    is_enabled=bool(b["is_enabled"]),
                ),
                actor_id=actor_id,
                actor_role=actor_role,
            )
        else:
            raise AppError("No rollback snapshot available for this job.", status_code=400, error_code="no_rollback_snapshot")

        self._update_job(job_id, status="ROLLED_BACK", completed_at=utc_now_iso())
        self._audit.record_audit(
            actor_id=actor_id,
            actor_role=actor_role,
            action="command.rollback",
            resource_type="execution_job",
            resource_id=str(job_id),
        )
        return self.get_job(job_id)
