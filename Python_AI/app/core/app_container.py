from __future__ import annotations

from dataclasses import dataclass

from fastapi import Request

from app.ai.providers.factory import AIProviderFactory
from app.ai.rag.knowledge_service import KnowledgeService
from app.ai.workflows.question_workflow import QuestionWorkflow
from app.core.config import Settings, settings as default_settings
from app.infrastructure.cache.cache_service import CacheService
from app.infrastructure.cache.redis_client import RedisClientManager
from app.infrastructure.codegen.generator import CodeGeneratorService
from app.infrastructure.database.platform_db import PlatformDatabase
from app.infrastructure.filesystem import SystemBackupService, SystemFilesystemService
from app.infrastructure.http.client import SharedHTTPClient
from app.infrastructure.security.ssrf import RateLimiter
from app.infrastructure.vector_store.chroma_store import ChromaVectorStore
from app.infrastructure.vector_store.embedding import EmbeddingService
from app.services.hr_system_service import HRSystemService
from app.services.accounting_service import AccountingService
from app.services.admin import (
    AuditService,
    CommandEngineService,
    DynamicExecutorService,
    DynamicToolService,
    EndpointManagementService,
    RuntimeConfigService,
    SkillManagementService,
    SystemRegistryService,
    SystemScaffoldingService,
)
from app.services.auth_service import AuthService
from app.services.inventory_service import InventoryService
from app.services.orders_service import OrdersService
from app.services.system_overview_service import SystemOverviewService
from app.services.tool_registry import DEFAULT_TOOLS, ToolRegistry
from app.systems.hr_system.client import HRSystemClient
from app.systems.accounting.client import AccountingClient
from app.systems.ai_context.client import AIContextClient
from app.systems.inventory.client import InventoryClient
from app.systems.orders.client import OrdersClient


@dataclass
class AppContainer:
    """Composition root wiring infrastructure, system clients, services, and AI workflows."""

    settings: Settings
    http_client: SharedHTTPClient
    redis_manager: RedisClientManager
    cache_service: CacheService
    embedding_service: EmbeddingService
    vector_store: ChromaVectorStore
    knowledge_service: KnowledgeService
    hr_system_client: HRSystemClient
    accounting_client: AccountingClient
    inventory_client: InventoryClient
    orders_client: OrdersClient
    ai_context_client: AIContextClient
    hr_system_service: HRSystemService
    accounting_service: AccountingService
    inventory_service: InventoryService
    orders_service: OrdersService
    system_overview_service: SystemOverviewService
    auth_service: AuthService
    platform_db: PlatformDatabase
    rate_limiter: RateLimiter
    login_rate_limiter: RateLimiter
    audit_service: AuditService
    system_registry_service: SystemRegistryService
    endpoint_management_service: EndpointManagementService
    dynamic_executor_service: DynamicExecutorService
    skill_management_service: SkillManagementService
    dynamic_tool_service: DynamicToolService
    runtime_config_service: RuntimeConfigService
    codegen_service: CodeGeneratorService
    filesystem_service: SystemFilesystemService
    backup_service: SystemBackupService
    system_scaffolding_service: SystemScaffoldingService
    command_engine_service: CommandEngineService
    tool_registry: ToolRegistry
    ai_provider_factory: AIProviderFactory
    question_workflow: QuestionWorkflow

    async def startup(self) -> None:
        self.platform_db.startup()
        self.platform_db.seed_from_runtime(
            base_url=self.settings.effective_api_base_url,
            timeout=self.settings.effective_api_timeout,
            default_tools=DEFAULT_TOOLS,
        )
        await self.http_client.startup()
        await self.redis_manager.startup()

    async def shutdown(self) -> None:
        await self.dynamic_executor_service.close()
        await self.http_client.close()
        await self.redis_manager.close()
        self.platform_db.close()


def build_container(cfg: Settings | None = None) -> AppContainer:
    """Construct the full dependency graph without creating ad-hoc clients in services or routes."""
    app_settings = cfg or default_settings

    http_client = SharedHTTPClient(
        base_url=app_settings.effective_api_base_url,
        timeout=app_settings.effective_api_timeout,
        verify_ssl=app_settings.dotnet_api_verify_ssl,
        default_token=app_settings.dotnet_api_token,
        max_retries=app_settings.http_max_retries,
        retry_backoff_seconds=app_settings.http_retry_backoff_seconds,
        max_connections=app_settings.http_max_connections,
        max_keepalive_connections=app_settings.http_max_keepalive_connections,
        system_label=".NET API",
    )
    redis_manager = RedisClientManager(app_settings.redis_url)
    cache_service = CacheService(
        redis_manager,
        max_memory_entries=app_settings.memory_cache_max_entries,
    )
    embedding_service = EmbeddingService(app_settings.embedding_model)
    vector_store = ChromaVectorStore(
        chroma_path=app_settings.chroma_path,
        embedding_service=embedding_service,
        default_top_k=app_settings.vector_top_k,
    )
    knowledge_service = KnowledgeService(vector_store)

    # Independent external system clients sharing one injected HTTP transport
    hr_system_client = HRSystemClient(http_client)
    accounting_client = AccountingClient(http_client)
    inventory_client = InventoryClient(http_client)
    orders_client = OrdersClient(http_client)
    ai_context_client = AIContextClient(http_client)

    # Business domain services
    hr_system_service = HRSystemService(hr_system_client)
    accounting_service = AccountingService(accounting_client)
    inventory_service = InventoryService(inventory_client)
    orders_service = OrdersService(orders_client)
    system_overview_service = SystemOverviewService(ai_context_client)

    # Admin platform infrastructure & services
    platform_db = PlatformDatabase(app_settings.platform_db_path)
    auth_service = AuthService(app_settings, platform_db)
    rate_limiter = RateLimiter(max_requests=app_settings.admin_rate_limit_per_minute, window_seconds=60)
    login_rate_limiter = RateLimiter(max_requests=15, window_seconds=60)
    audit_service = AuditService(platform_db)
    codegen_service = CodeGeneratorService()
    filesystem_service = SystemFilesystemService()
    backup_service = SystemBackupService(filesystem_service)
    system_scaffolding_service = SystemScaffoldingService(
        fs=filesystem_service,
        backup=backup_service,
        codegen=codegen_service,
        audit=audit_service,
    )
    system_registry_service = SystemRegistryService(
        platform_db, app_settings, audit_service, scaffolding=system_scaffolding_service
    )
    endpoint_management_service = EndpointManagementService(
        platform_db, audit_service, scaffolding=system_scaffolding_service
    )
    dynamic_executor_service = DynamicExecutorService(
        platform_db, app_settings, http_client, audit_service
    )
    skill_management_service = SkillManagementService(platform_db, audit_service)
    runtime_config_service = RuntimeConfigService(platform_db, app_settings, audit_service)

    # AI layer components
    tool_registry = ToolRegistry(
        settings=app_settings,
        accounting_service=accounting_service,
        system_overview_service=system_overview_service,
        http_client=http_client,
        db=platform_db,
        dynamic_executor=dynamic_executor_service,
    )
    dynamic_tool_service = DynamicToolService(
        platform_db, tool_registry, dynamic_executor_service, audit_service
    )
    command_engine_service = CommandEngineService(
        db=platform_db,
        systems=system_registry_service,
        endpoints=endpoint_management_service,
        skills=skill_management_service,
        tools=dynamic_tool_service,
        codegen=codegen_service,
        audit=audit_service,
    )
    ai_provider_factory = AIProviderFactory(app_settings)
    question_workflow = QuestionWorkflow(
        settings=app_settings,
        provider_factory=ai_provider_factory,
        knowledge_service=knowledge_service,
        cache_service=cache_service,
        tool_registry=tool_registry,
    )

    return AppContainer(
        settings=app_settings,
        http_client=http_client,
        redis_manager=redis_manager,
        cache_service=cache_service,
        embedding_service=embedding_service,
        vector_store=vector_store,
        knowledge_service=knowledge_service,
        hr_system_client=hr_system_client,
        accounting_client=accounting_client,
        inventory_client=inventory_client,
        orders_client=orders_client,
        ai_context_client=ai_context_client,
        accounting_service=accounting_service,
        hr_system_service=hr_system_service,
        inventory_service=inventory_service,
        orders_service=orders_service,
        system_overview_service=system_overview_service,
        auth_service=auth_service,
        platform_db=platform_db,
        rate_limiter=rate_limiter,
        login_rate_limiter=login_rate_limiter,
        audit_service=audit_service,
        system_registry_service=system_registry_service,
        endpoint_management_service=endpoint_management_service,
        dynamic_executor_service=dynamic_executor_service,
        skill_management_service=skill_management_service,
        dynamic_tool_service=dynamic_tool_service,
        runtime_config_service=runtime_config_service,
        codegen_service=codegen_service,
        filesystem_service=filesystem_service,
        backup_service=backup_service,
        system_scaffolding_service=system_scaffolding_service,
        command_engine_service=command_engine_service,
        tool_registry=tool_registry,
        ai_provider_factory=ai_provider_factory,
        question_workflow=question_workflow,
    )


def get_container(request: Request) -> AppContainer:
    return request.app.state.container


def get_accounting_service(request: Request) -> AccountingService:
    return get_container(request).accounting_service


def get_inventory_service(request: Request) -> InventoryService:
    return get_container(request).inventory_service


def get_orders_service(request: Request) -> OrdersService:
    return get_container(request).orders_service


def get_system_overview_service(request: Request) -> SystemOverviewService:
    return get_container(request).system_overview_service


def get_cache_service(request: Request) -> CacheService:
    return get_container(request).cache_service


def get_knowledge_service(request: Request) -> KnowledgeService:
    return get_container(request).knowledge_service


def get_question_workflow(request: Request) -> QuestionWorkflow:
    return get_container(request).question_workflow


def get_auth_service(request: Request) -> AuthService:
    return get_container(request).auth_service


def get_system_registry_service(request: Request) -> SystemRegistryService:
    return get_container(request).system_registry_service


def get_endpoint_management_service(request: Request) -> EndpointManagementService:
    return get_container(request).endpoint_management_service


def get_dynamic_executor_service(request: Request) -> DynamicExecutorService:
    return get_container(request).dynamic_executor_service


def get_skill_management_service(request: Request) -> SkillManagementService:
    return get_container(request).skill_management_service


def get_dynamic_tool_service(request: Request) -> DynamicToolService:
    return get_container(request).dynamic_tool_service


def get_runtime_config_service(request: Request) -> RuntimeConfigService:
    return get_container(request).runtime_config_service


def get_command_engine_service(request: Request) -> CommandEngineService:
    return get_container(request).command_engine_service


def get_audit_service(request: Request) -> AuditService:
    return get_container(request).audit_service


def get_codegen_service(request: Request) -> CodeGeneratorService:
    return get_container(request).codegen_service


def get_rate_limiter(request: Request) -> RateLimiter:
    return get_container(request).rate_limiter


def get_login_rate_limiter(request: Request) -> RateLimiter:
    return get_container(request).login_rate_limiter


def get_hr_system_service(request: Request) -> HRSystemService:
    return get_container(request).hr_system_service
