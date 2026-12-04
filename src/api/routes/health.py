"""Health route that reports API readiness without touching RAG services."""
from fastapi import APIRouter, Depends

from src.api.config import ApiSettings
from src.api.dependencies import get_api_settings
from src.api.schemas.health import HealthResponse


router = APIRouter(tags=["system"])


@router.get("/health", response_model=HealthResponse)
def get_health(settings: ApiSettings = Depends(get_api_settings)) -> HealthResponse:
    """Return API readiness without creating collections or loading models."""
    return HealthResponse(
        status="ok",
        service="ro-ai-rag-api",
        vector_backend=settings.vector_backend,
        vector_collection=settings.vector_collection_name,
    )
