"""Health endpoint response schema."""

from typing import Literal

from pydantic import BaseModel

from app.config import AppEnvironment


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    service: str
    version: str
    environment: AppEnvironment
    # No trained/validated TSL model is loaded in the MVP scaffold.
    model: Literal["not_configured"] = "not_configured"
