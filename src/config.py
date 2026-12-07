"""Đọc và kiểm tra cấu hình không nhạy cảm của ứng dụng."""
from __future__ import annotations

from copy import deepcopy
import logging
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import yaml


DEFAULT_CONFIG: dict[str, dict[str, Any]] = {
    "chunking": {
        "strategy": "recursive",
        "chunk_size": 700,
        "chunk_overlap": 100,
    },
    "retrieval": {
        "top_k": 5, "min_score": 0.5, "strategy": "dense",
        "rrf_k": 60, "bm25_k1": 1.2, "bm25_b": 0.75,
        "advanced_enabled": False, "multi_hop_limit": 2,
    },
    "models": {
        "embedding": "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        "gemini": "gemini-2.5-flash",
    },
    "vectordb": {
        "backend": "local",
        "storage_path": "qdrant_storage",
        "collection_name": "rag_demo",
        "url": "http://localhost:6333",
        "metadata_path": "qdrant_docker_metadata",
        "cloud_metadata_path": "qdrant_cloud_metadata",
        "cloud_collection_name": "rag_cloud",
    },
    "logging": {"level": "INFO", "file": "logs/app.log"},
    "prompts": {
        "context_token_budget": 1200,
        "summary_max_gemini_calls": 24,
        "summary_max_processing_seconds": 120,
        "summary_max_context_chars": 40000,
    },
    "llm": {
        "timeout_seconds": 30,
        "temperature": 0.0,
        "claim_validation_mode": "advisory",
    },
    "evaluation": {
        "embedding_models": [
            "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
        ]
    },
    "api": {
        "host": "127.0.0.1",
        "port": 8000,
        "cors_origins": ["http://localhost:5173", "http://127.0.0.1:5173"],
    },
    "application": {
        "storage_path": "app_storage",
        "vector_storage_path": "app_storage/qdrant_storage",
        "originals_directory": "originals",
        "allowed_extensions": [".txt", ".pdf", ".docx", ".md"],
        "max_file_size_bytes": 100 * 1024 * 1024,
        "max_active_documents": 1_000,
        "max_storage_bytes": 10 * 1024 * 1024 * 1024,
        "upload_chunk_size_bytes": 1024 * 1024,
        "embedding_batch_size": 32,
        "vector_collection_name": "rag_app_minilm_v1",
    },
    "auth": {"session_ttl_seconds": 7 * 24 * 60 * 60},
}


def load_config(config_path: str | Path = "config.yaml") -> dict[str, dict[str, Any]]:
    """Trả về cấu hình đã được hợp nhất với giá trị mặc định."""
    path = Path(config_path)
    if not path.is_file():
        raise FileNotFoundError(f"Configuration file not found: {path}")

    with path.open(encoding="utf-8") as config_file:
        loaded_config = yaml.safe_load(config_file) or {}

    if not isinstance(loaded_config, dict):
        raise ValueError("Configuration must be a YAML mapping")

    # Sao chép sâu để cấu hình từng lần đọc không làm đổi giá trị mặc định.
    config = deepcopy(DEFAULT_CONFIG)
    for section, values in loaded_config.items():
        if section not in config:
            raise ValueError(f"Unknown configuration section: {section}")
        if not isinstance(values, dict):
            raise ValueError(f"Configuration section '{section}' must be a mapping")
        # Chặn lỗi gõ sai vì cấu hình là nguồn hành vi của pipeline.
        unknown_keys = values.keys() - config[section].keys()
        if unknown_keys:
            names = ", ".join(sorted(unknown_keys))
            raise ValueError(f"Unknown configuration keys in '{section}': {names}")
        config[section].update(values)

    _validate_config(config)
    return config


def _validate_config(config: dict[str, dict[str, Any]]) -> None:
    chunking = config["chunking"]
    strategy = chunking["strategy"]
    if strategy not in {"fixed", "recursive", "structure_aware"}:
        raise ValueError(
            "chunking.strategy must be 'fixed', 'recursive', or 'structure_aware'"
        )

    chunk_size = chunking["chunk_size"]
    chunk_overlap = chunking["chunk_overlap"]
    if (
        not isinstance(chunk_size, int)
        or isinstance(chunk_size, bool)
        or chunk_size <= 0
    ):
        raise ValueError("chunking.chunk_size must be a positive integer")
    if not isinstance(chunk_overlap, int) or isinstance(chunk_overlap, bool):
        raise ValueError("chunking.chunk_overlap must be an integer")
    if not 0 <= chunk_overlap < chunk_size:
        raise ValueError(
            "chunking.chunk_overlap must satisfy 0 <= overlap < chunk_size"
        )

    top_k = config["retrieval"]["top_k"]
    if not isinstance(top_k, int) or isinstance(top_k, bool) or top_k <= 0:
        raise ValueError("retrieval.top_k must be a positive integer")

    retrieval = config["retrieval"]
    if not isinstance(retrieval["advanced_enabled"], bool):
        raise ValueError("retrieval.advanced_enabled must be a boolean")
    if (
        not isinstance(retrieval["multi_hop_limit"], int)
        or isinstance(retrieval["multi_hop_limit"], bool)
        or not 0 <= retrieval["multi_hop_limit"] <= 3
    ):
        raise ValueError("retrieval.multi_hop_limit must be between 0 and 3")
    if retrieval["strategy"] not in {"dense", "hybrid"}:
        raise ValueError("retrieval.strategy must be 'dense' or 'hybrid'")
    if (
        not isinstance(retrieval["rrf_k"], int)
        or isinstance(retrieval["rrf_k"], bool)
        or retrieval["rrf_k"] <= 0
    ):
        raise ValueError("retrieval.rrf_k must be a positive integer")
    for key, lower, upper in (("bm25_k1", 0, None), ("bm25_b", 0, 1)):
        value = retrieval[key]
        if (
            not isinstance(value, (int, float))
            or isinstance(value, bool)
            or value < lower
            or (upper is None and value == lower)
            or (upper is not None and value > upper)
        ):
            raise ValueError(f"retrieval.{key} is outside its supported range")

    min_score = config["retrieval"]["min_score"]
    if (
        not isinstance(min_score, (int, float))
        or isinstance(min_score, bool)
        or not 0 <= min_score <= 1
    ):
        raise ValueError("retrieval.min_score must be a number between 0 and 1")

    for section, key in (("models", "embedding"), ("models", "gemini")):
        if (
            not isinstance(config[section][key], str)
            or not config[section][key].strip()
        ):
            raise ValueError(f"{section}.{key} must be a non-empty string")

    vectordb = config["vectordb"]
    if vectordb["backend"] not in {"local", "docker", "cloud"}:
        raise ValueError("vectordb.backend must be 'local', 'docker', or 'cloud'")
    for key in (
        "storage_path",
        "collection_name",
        "url",
        "metadata_path",
        "cloud_metadata_path",
        "cloud_collection_name",
    ):
        value = vectordb[key]
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"vectordb.{key} must be a non-empty string")

    logging_config = config["logging"]
    level = logging_config["level"]
    if (
        not isinstance(level, str)
        or logging.getLevelName(level.upper()) == f"Level {level.upper()}"
    ):
        raise ValueError("logging.level must be a valid logging level")
    log_file = logging_config["file"]
    if not isinstance(log_file, str) or not log_file.strip():
        raise ValueError("logging.file must be a non-empty string")

    context_token_budget = config["prompts"]["context_token_budget"]
    if (
        not isinstance(context_token_budget, int)
        or isinstance(context_token_budget, bool)
        or context_token_budget <= 0
    ):
        raise ValueError("prompts.context_token_budget must be a positive integer")

    for key in (
        "summary_max_gemini_calls",
        "summary_max_processing_seconds",
        "summary_max_context_chars",
    ):
        value = config["prompts"][key]
        if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
            raise ValueError(f"prompts.{key} must be a positive integer")

    timeout_seconds = config["llm"]["timeout_seconds"]
    if (
        not isinstance(timeout_seconds, int)
        or isinstance(timeout_seconds, bool)
        or timeout_seconds <= 0
    ):
        raise ValueError("llm.timeout_seconds must be a positive integer")
    temperature = config["llm"]["temperature"]
    if (
        not isinstance(temperature, (int, float))
        or isinstance(temperature, bool)
        or not 0 <= temperature <= 2
    ):
        raise ValueError("llm.temperature must be a number between 0 and 2")
    if config["llm"]["claim_validation_mode"] not in {"advisory", "strict"}:
        raise ValueError("llm.claim_validation_mode must be advisory or strict")

    evaluation_models = config["evaluation"]["embedding_models"]
    if not isinstance(evaluation_models, list) or not evaluation_models:
        raise ValueError("evaluation.embedding_models must be a non-empty list")
    if not all(isinstance(model, str) and model.strip() for model in evaluation_models):
        raise ValueError("evaluation.embedding_models must contain non-empty strings")

    api_config = config["api"]
    host = api_config["host"]
    if host not in {"127.0.0.1", "localhost"}:
        raise ValueError("api.host must be a local development host")
    port = api_config["port"]
    if not isinstance(port, int) or isinstance(port, bool) or not 1 <= port <= 65535:
        raise ValueError("api.port must be an integer between 1 and 65535")
    cors_origins = api_config["cors_origins"]
    if not isinstance(cors_origins, list) or not cors_origins:
        raise ValueError("api.cors_origins must be a non-empty list")
    if not all(_is_local_origin(origin) for origin in cors_origins):
        raise ValueError("api.cors_origins must contain only local development origins")

    application = config["application"]
    for key in (
        "storage_path",
        "vector_storage_path",
        "originals_directory",
        "vector_collection_name",
    ):
        value = application[key]
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"application.{key} must be a non-empty string")
    originals_directory = application["originals_directory"]
    if Path(originals_directory).name != originals_directory:
        raise ValueError("application.originals_directory must be a directory name")
    allowed_extensions = application["allowed_extensions"]
    if not isinstance(allowed_extensions, list) or not allowed_extensions:
        raise ValueError("application.allowed_extensions must be a non-empty list")
    if not all(
        isinstance(extension, str) and extension.startswith(".")
        for extension in allowed_extensions
    ):
        raise ValueError(
            "application.allowed_extensions must contain dotted extensions"
        )
    for key in (
        "max_file_size_bytes",
        "max_active_documents",
        "max_storage_bytes",
        "upload_chunk_size_bytes",
        "embedding_batch_size",
    ):
        value = application[key]
        if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
            raise ValueError(f"application.{key} must be a positive integer")
    if application["vector_collection_name"] == vectordb["collection_name"]:
        raise ValueError(
            "application.vector_collection_name must differ from "
            "vectordb.collection_name"
        )

    session_ttl_seconds = config["auth"]["session_ttl_seconds"]
    if (
        not isinstance(session_ttl_seconds, int)
        or isinstance(session_ttl_seconds, bool)
        or session_ttl_seconds <= 0
    ):
        raise ValueError("auth.session_ttl_seconds must be a positive integer")


def _is_local_origin(origin: Any) -> bool:
    if not isinstance(origin, str):
        return False
    parsed_origin = urlparse(origin)
    return parsed_origin.scheme == "http" and parsed_origin.hostname in {
        "localhost",
        "127.0.0.1",
    }
