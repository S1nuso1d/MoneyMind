from fastapi import FastAPI

from app.api.routes.health import router as health_router
from app.core.config import settings

app = FastAPI(
    title=settings.app_name,
    description="Personal finance management platform.",
    version="0.1.0",
    debug=settings.debug,
)

app.include_router(health_router, prefix=settings.api_v1_prefix)


@app.get("/", tags=["root"])
async def root() -> dict[str, str]:
    return {
        "name": "MoneyMind API",
        "status": "running",
        "docs": "/docs",
    }
