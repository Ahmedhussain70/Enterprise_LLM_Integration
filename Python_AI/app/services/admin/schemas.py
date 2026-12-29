from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

HttpMethod = Literal["GET", "POST", "PUT", "PATCH", "DELETE"]
AuthScheme = Literal["none", "bearer_env", "bearer_user"]


class SystemCreateRequest(BaseModel):
    system_key: str = Field(min_length=2, max_length=48, pattern=r"^[a-z][a-z0-9_]*$")
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=500)
    base_url: str = Field(min_length=7, max_length=500)
    auth_scheme: AuthScheme = "none"
    # References an env variable NAME (e.g. DOTNET_API_TOKEN), never a raw secret value
    auth_env_var: str = Field(default="", max_length=80, pattern=r"^$|^[A-Z][A-Z0-9_]*$")
    is_enabled: bool = True
    sync_filesystem: bool = True


class SystemUpdateRequest(BaseModel):
    system_key: str | None = Field(default=None, min_length=2, max_length=48, pattern=r"^[a-z][a-z0-9_]*$")
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    base_url: str | None = Field(default=None, min_length=7, max_length=500)
    auth_scheme: AuthScheme | None = None
    auth_env_var: str | None = Field(default=None, max_length=80, pattern=r"^$|^[A-Z][A-Z0-9_]*$")
    is_enabled: bool | None = None
    sync_filesystem: bool = True


class EndpointCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=80, pattern=r"^[a-z][a-z0-9_]*$")
    method: HttpMethod = "GET"
    path: str = Field(min_length=1, max_length=240)
    description: str = Field(default="", max_length=500)
    parameters: list[dict[str, Any]] | dict[str, Any] = Field(default_factory=list)
    request_schema: dict[str, Any] = Field(default_factory=dict)
    response_schema: dict[str, Any] = Field(default_factory=dict)
    auth_required: bool = False
    timeout_seconds: float = Field(default=30.0, ge=1.0, le=120.0)
    is_enabled: bool = True
    delete_permitted: bool = False
    register_as_tool: bool = False
    tool_name: str | None = Field(default=None, max_length=80)
    tool_description: str | None = Field(default=None, max_length=500)
    sync_filesystem: bool = True


class EndpointUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=80, pattern=r"^[a-z][a-z0-9_]*$")
    method: HttpMethod | None = None
    path: str | None = Field(default=None, min_length=1, max_length=240)
    description: str | None = Field(default=None, max_length=500)
    parameters: list[dict[str, Any]] | dict[str, Any] | None = None
    request_schema: dict[str, Any] | None = None
    response_schema: dict[str, Any] | None = None
    auth_required: bool | None = None
    timeout_seconds: float | None = Field(default=None, ge=1.0, le=120.0)
    is_enabled: bool | None = None
    delete_permitted: bool | None = None
    sync_filesystem: bool = True


class SkillCreateRequest(BaseModel):
    skill_key: str = Field(min_length=2, max_length=80, pattern=r"^[a-z][a-z0-9_-]*$")
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=500)
    system_id: int | None = None
    instructions: str = Field(default="", max_length=10000)
    required_tools: list[str] = Field(default_factory=list)
    required_endpoints: list[str] = Field(default_factory=list)
    is_enabled: bool = True


class SkillUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    system_id: int | None = None
    instructions: str | None = Field(default=None, max_length=10000)
    required_tools: list[str] | None = None
    required_endpoints: list[str] | None = None
    is_enabled: bool | None = None


class ToolCreateRequest(BaseModel):
    tool_name: str = Field(min_length=2, max_length=80, pattern=r"^[a-z][a-z0-9_]*$")
    system_id: int
    endpoint_id: int | None = None
    description: str = Field(default="", max_length=500)
    input_schema: dict[str, Any] = Field(default_factory=dict)
    allowed_roles: list[str] = Field(default_factory=lambda: ["admin", "user"])
    is_enabled: bool = True


class ToolUpdateRequest(BaseModel):
    system_id: int | None = None
    endpoint_id: int | None = None
    description: str | None = Field(default=None, max_length=500)
    input_schema: dict[str, Any] | None = None
    allowed_roles: list[str] | None = None
    is_enabled: bool | None = None


class DynamicExecuteRequest(BaseModel):
    endpoint_id: int
    params: dict[str, Any] = Field(default_factory=dict)
    body: dict[str, Any] | None = None


class CommandSubmitRequest(BaseModel):
    command_type: str = Field(min_length=2, max_length=80)
    target_system: str = Field(default="", max_length=80)
    target_endpoint: str = Field(default="", max_length=120)
    payload: dict[str, Any] = Field(default_factory=dict)
    require_approval: bool = True
    run_async: bool = False


class ApprovalDecisionRequest(BaseModel):
    decision: Literal["APPROVED", "REJECTED"]
    comment: str = Field(default="", max_length=500)


class RuntimeConfigUpdateRequest(BaseModel):
    """Non-secret runtime settings only (secrets remain strictly in .env)."""

    ai_provider: Literal["gemini", "claude"] | None = None
    gemini_model: str | None = Field(default=None, min_length=2, max_length=100)
    claude_model: str | None = Field(default=None, min_length=2, max_length=100)
    vector_top_k: int | None = Field(default=None, ge=1, le=50)
    cache_ttl_seconds: int | None = Field(default=None, ge=0, le=86400)
    answer_cache_ttl_seconds: int | None = Field(default=None, ge=0, le=86400)
    conversation_ttl_seconds: int | None = Field(default=None, ge=60, le=86400)
