"""Optimization API endpoint."""

from fastapi import APIRouter

from app.schemas.optimization import OptimizationRequest, OptimizationResponse
from app.services.optimizer import optimize

router = APIRouter(prefix="/optimization", tags=["Optimization"])


@router.post("/best-fit", response_model=OptimizationResponse)
async def find_best_fit(payload: OptimizationRequest) -> OptimizationResponse:
    """Return ranked alternative roll-fit groups for all submitted orders."""
    result = optimize(payload)
    return OptimizationResponse(**result)
