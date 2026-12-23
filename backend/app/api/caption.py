"""Caption registry status endpoint (no vocabulary contents)."""

from fastapi import APIRouter, Request

from app.schemas.caption import CaptionStatusResponse

router = APIRouter(tags=["system"])


@router.get(
    "/caption/status",
    response_model=CaptionStatusResponse,
    summary="Gloss registry readiness",
)
async def get_caption_status(request: Request) -> CaptionStatusResponse:
    caption_service = request.app.state.caption_service
    return caption_service.status()
