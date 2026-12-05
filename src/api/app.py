"""Create the FastAPI application without initializing RAG infrastructure."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api.routes.auth import router as auth_router
from src.api.config import ApiSettings
from src.api.routes.health import router as health_router
from src.auth.service import create_authentication_service
from src.config import load_config
from src.indexing.service import create_document_index_service
from src.api.routes.documents import router as documents_router
from src.api.routes.chat import router as chat_router
from src.chat.service import create_chat_service
from src.storage.document_service import create_document_storage
from src.utils.helpers import setup_logging


def create_app(config: Mapping[str, Mapping[str, Any]] | None = None) -> FastAPI:
    """Create the local API without contacting external services."""
    resolved_config = config if config is not None else load_config()
    setup_logging(resolved_config)
    settings = ApiSettings.from_config(resolved_config)
    app = FastAPI(
        title="Ro AI RAG API",
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )
    app.state.api_settings = settings
    app.state.auth_service = create_authentication_service(resolved_config)
    app.state.document_storage_service = create_document_storage(resolved_config)
    app.state.document_index_service = create_document_index_service(
        resolved_config,
        app.state.document_storage_service,
    )
    app.state.chat_service = create_chat_service(
        resolved_config,
        app.state.document_storage_service,
    )
    _add_cors_middleware(app, settings)
    app.include_router(health_router, prefix="/api")
    app.include_router(auth_router, prefix="/api")
    app.include_router(documents_router, prefix="/api")
    app.include_router(chat_router, prefix="/api")
    return app


def _add_cors_middleware(app: FastAPI, settings: ApiSettings) -> None:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )
