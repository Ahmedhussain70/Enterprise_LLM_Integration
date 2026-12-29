from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.hr_system_routes import router as hr_system_router
from app.api.v1.accounting_routes import router as accounting_router
from app.api.v1.admin.router import admin_router
from app.api.v1.ai_routes import ai_context_router, ask_router
from app.api.v1.auth_routes import router as auth_router
from app.api.v1.dynamic_loader import discover_and_mount_dynamic_routers
from app.api.v1.health_routes import router as health_router
from app.api.v1.inventory_routes import router as inventory_router
from app.api.v1.orders_routes import router as orders_router

v1_router = APIRouter()
v1_router.include_router(health_router)
v1_router.include_router(auth_router)
v1_router.include_router(ask_router)
v1_router.include_router(admin_router)
v1_router.include_router(accounting_router, prefix="/accounting")
v1_router.include_router(inventory_router, prefix="/inventory")
v1_router.include_router(orders_router, prefix="/orders")
v1_router.include_router(ai_context_router, prefix="/ai")

# Dynamically discover and mount any valid custom system routers (*_routes.py)
DYNAMIC_ROUTER_STATUS = discover_and_mount_dynamic_routers(v1_router)
v1_router.include_router(hr_system_router, prefix="/hr_system")
