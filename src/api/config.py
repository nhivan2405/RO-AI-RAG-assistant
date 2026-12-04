"""Translate validated project configuration into API settings."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ApiSettings:
    """Non-sensitive settings used by the local API."""

    host: str
    port: int
    cors_origins: tuple[str, ...]
    storage_path: str
    originals_directory: str
    vector_collection_name: str
    vector_backend: str

    @classmethod
    def from_config(cls, config: Mapping[str, Mapping[str, Any]]) -> "ApiSettings":
        """Create API settings after project configuration validation."""
        api_config = config["api"]
        application_config = config["application"]
        return cls(
            host=str(api_config["host"]),
            port=int(api_config["port"]),
            cors_origins=tuple(str(origin) for origin in api_config["cors_origins"]),
            storage_path=str(application_config["storage_path"]),
            originals_directory=str(application_config["originals_directory"]),
            vector_collection_name=str(application_config["vector_collection_name"]),
            vector_backend=str(config["vectordb"]["backend"]),
        )
