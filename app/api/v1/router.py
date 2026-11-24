"""API v1 router composition."""

from fastapi import APIRouter

from app.api.v1.endpoints import calculations, health, optimization, system, zerowaste

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(system.router)
api_router.include_router(optimization.router)
api_router.include_router(calculations.router)
api_router.include_router(zerowaste.router)
