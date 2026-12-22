"""Model status endpoint (readiness only; no weights or metrics)."""

from fastapi import APIRouter, Request

from app.schemas.prediction import ModelStatusResponse

router = APIRouter(tags=["system"])


@router.get(
    "/model/status",
    response_model=ModelStatusResponse,
    summary="Recognition model readiness",
)
async def get_model_status(request: Request) -> ModelStatusResponse:
    registry = request.app.state.model_registry
    return registry.status()
