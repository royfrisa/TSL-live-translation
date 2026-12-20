from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.websocket import router as websocket_router

app = FastAPI(
    title="TSL Bilingual Caption API",
    version="0.1.0",
    description="MVP scaffold. Sign recognition is not configured yet.",
)

# Local development only. Restrict origins explicitly before deployment.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

app.include_router(websocket_router)


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "tsl-caption-api", "model": "not_configured"}
