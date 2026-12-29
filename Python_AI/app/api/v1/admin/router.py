from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.v1.admin.audit_routes import router as audit_router
from app.api.v1.admin.commands_routes import router as commands_router
from app.api.v1.admin.config_routes import router as config_router
from app.api.v1.admin.endpoints_routes import router as endpoints_router
from app.api.v1.admin.executor_routes import router as executor_router
from app.api.v1.admin.skills_routes import router as skills_router
from app.api.v1.admin.systems_routes import router as systems_router
from app.api.v1.admin.tools_routes import router as tools_router
from app.api.v1.admin.users_routes import router as users_router
from app.core.app_container import get_rate_limiter
from app.infrastructure.security.ssrf import RateLimiter
from app.services.auth_service import AuthenticatedUser, require_admin


async def enforce_admin_rate_limit(
    user: AuthenticatedUser = Depends(require_admin),
    limiter: RateLimiter = Depends(get_rate_limiter),
) -> None:
    limiter.check(f"admin:{user.user_id}")


admin_router = APIRouter(
    prefix="/admin",
    dependencies=[Depends(require_admin), Depends(enforce_admin_rate_limit)],
)
admin_router.include_router(systems_router)
admin_router.include_router(endpoints_router)
admin_router.include_router(executor_router)
admin_router.include_router(skills_router)
admin_router.include_router(tools_router)
admin_router.include_router(commands_router)
admin_router.include_router(config_router)
admin_router.include_router(audit_router)
admin_router.include_router(users_router)
