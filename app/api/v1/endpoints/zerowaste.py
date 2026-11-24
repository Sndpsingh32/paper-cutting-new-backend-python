"""ZeroWaste parity endpoints (versioned, read-only)."""

from fastapi import APIRouter

from app.schemas.zerowaste_optimize import (
    ShareSummaryInput,
    ShareSummaryResult,
    FulfillmentSimInput,
    FulfillmentSimResult,
    ZeroWasteGeneticOptimizeRequest,
    ZeroWasteGeneticOptimizeResponse,
    ZeroWasteOptimizeOrdersRequest,
    ZeroWasteOptimizeOrdersResponse,
)
from app.services.zerowaste_optimizer import build_client_share_summary, genetic_optimize, optimize_orders, simulate_fulfillment

router = APIRouter(prefix="/zerowaste", tags=["ZeroWaste"])


@router.post("/optimize-orders", response_model=ZeroWasteOptimizeOrdersResponse)
async def optimize_orders_endpoint(
    payload: ZeroWasteOptimizeOrdersRequest,
) -> ZeroWasteOptimizeOrdersResponse:
    """Strict-parity optimizeOrders (admin ZeroWaste logic port)."""
    results = optimize_orders(
        reel=payload.reel,
        orders=payload.orders,
        seed=payload.seed,
        original_orders=payload.original_orders,
        config=payload.config,
    )
    return ZeroWasteOptimizeOrdersResponse(results=results)


@router.post("/genetic-optimize", response_model=ZeroWasteGeneticOptimizeResponse)
async def genetic_optimize_endpoint(
    payload: ZeroWasteGeneticOptimizeRequest,
) -> ZeroWasteGeneticOptimizeResponse:
    """Strict-parity geneticOptimize (admin ZeroWaste logic port)."""
    sequence = await genetic_optimize(
        reels=payload.reels,
        orders=payload.orders,
        seed=payload.seed,
        config=payload.config,
    )
    return ZeroWasteGeneticOptimizeResponse(sequence=sequence)


@router.post("/simulate-fulfillment", response_model=FulfillmentSimResult)
async def simulate_fulfillment_endpoint(payload: FulfillmentSimInput) -> dict:
    """Read-only logical simulation for skip/fixed/full/manual fulfillment. No DB mutation."""
    return simulate_fulfillment(
        best_opt=payload.best_opt,
        orders=payload.orders,
        strip_modes=[m.model_dump() for m in payload.strip_modes],
    )


@router.post("/share-summary", response_model=ShareSummaryResult)
async def share_summary_endpoint(payload: ShareSummaryInput) -> dict:
    """Read-only logical share summary generation. No DB mutation."""
    return build_client_share_summary(payload.phone, payload.client_name, payload.orders, payload.group_results, payload.selected_roll_indices)
