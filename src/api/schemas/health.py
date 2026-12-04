"""Response schema for the health endpoint."""
from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Public, non-sensitive local API readiness information."""

    status: str
    service: str
    vector_backend: str
    vector_collection: str
