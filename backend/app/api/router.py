"""Aggregates every HTTP and WebSocket route exposed by the application."""

from fastapi import APIRouter

from app.api import caption, health, model, websocket

api_router = APIRouter()
api_router.include_router(health.router, prefix="/api")
api_router.include_router(model.router, prefix="/api")
api_router.include_router(caption.router, prefix="/api")
api_router.include_router(websocket.router)
