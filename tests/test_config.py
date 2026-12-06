import tempfile
import unittest
from pathlib import Path

from src.config import load_config


# Bảo vệ schema cấu hình và các backend hợp lệ.
class ConfigTest(unittest.TestCase):
    def test_loads_defaults_for_missing_values(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.yaml"
            path.write_text("chunking:\n  chunk_size: 256\n", encoding="utf-8")

            config = load_config(path)

        self.assertEqual(config["chunking"]["strategy"], "recursive")
        self.assertEqual(config["chunking"]["chunk_size"], 256)
        self.assertEqual(config["retrieval"]["top_k"], 5)
        self.assertEqual(config["retrieval"]["min_score"], 0.5)
        self.assertEqual(config["vectordb"]["storage_path"], "qdrant_storage")
        self.assertEqual(config["vectordb"]["collection_name"], "rag_demo")
        self.assertEqual(config["vectordb"]["backend"], "local")
        self.assertEqual(config["logging"]["level"], "INFO")
        self.assertEqual(config["logging"]["file"], "logs/app.log")
        self.assertEqual(config["prompts"]["summary_max_gemini_calls"], 24)
        self.assertEqual(config["prompts"]["summary_max_processing_seconds"], 120)
        self.assertEqual(config["prompts"]["summary_max_context_chars"], 40000)
        self.assertEqual(config["llm"]["temperature"], 0.0)

    def test_rejects_invalid_claim_validation_mode(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.yaml"
            path.write_text("llm:\n  claim_validation_mode: disabled\n", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "claim_validation_mode"):
                load_config(path)

    def test_rejects_temperature_outside_supported_range(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.yaml"
            path.write_text("llm:\n  temperature: 2.1\n", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "llm.temperature"):
                load_config(path)

    def test_rejects_non_positive_summary_resource_limits(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.yaml"
            path.write_text("prompts:\n  summary_max_context_chars: 0\n", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "summary_max_context_chars"):
                load_config(path)

    def test_rejects_invalid_overlap(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.yaml"
            path.write_text("chunking:\n  chunk_size: 100\n  chunk_overlap: 100\n", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "chunking.chunk_overlap"):
                load_config(path)

    def test_accepts_structure_aware_chunking(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.yaml"
            path.write_text("chunking:\n  strategy: structure_aware\n", encoding="utf-8")

            config = load_config(path)

        self.assertEqual(config["chunking"]["strategy"], "structure_aware")

    def test_rejects_invalid_min_score(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.yaml"
            path.write_text("retrieval:\n  min_score: 1.1\n", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "retrieval.min_score"):
                load_config(path)

    def test_rejects_invalid_logging_level(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.yaml"
            path.write_text("logging:\n  level: INVALID\n", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "logging.level"):
                load_config(path)

    def test_accepts_docker_vector_backend(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.yaml"
            path.write_text("vectordb:\n  backend: docker\n", encoding="utf-8")

            config = load_config(path)

        self.assertEqual(config["vectordb"]["backend"], "docker")

    def test_accepts_cloud_vector_backend(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.yaml"
            path.write_text("vectordb:\n  backend: cloud\n", encoding="utf-8")

            config = load_config(path)

        self.assertEqual(config["vectordb"]["backend"], "cloud")

    def test_rejects_unknown_vector_backend(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.yaml"
            path.write_text("vectordb:\n  backend: invalid\n", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "vectordb.backend"):
                load_config(path)

    def test_loads_local_api_and_application_defaults(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.yaml"
            path.write_text("{}\n", encoding="utf-8")

            config = load_config(path)

        self.assertEqual(config["api"]["host"], "127.0.0.1")
        self.assertEqual(config["api"]["port"], 8000)
        self.assertEqual(config["application"]["storage_path"], "app_storage")
        self.assertEqual(config["application"]["originals_directory"], "originals")
        self.assertEqual(config["application"]["max_file_size_bytes"], 100 * 1024 * 1024)
        self.assertEqual(config["application"]["max_active_documents"], 1_000)
        self.assertEqual(config["application"]["max_storage_bytes"], 10 * 1024 * 1024 * 1024)
        self.assertEqual(config["application"]["upload_chunk_size_bytes"], 1024 * 1024)
        self.assertEqual(config["application"]["embedding_batch_size"], 32)
        self.assertEqual(config["auth"]["session_ttl_seconds"], 7 * 24 * 60 * 60)
        self.assertEqual(
            config["application"]["vector_collection_name"], "rag_app_minilm_v1"
        )

    def test_rejects_non_local_cors_origin(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.yaml"
            path.write_text(
                "api:\n  cors_origins:\n    - https://example.com\n",
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "api.cors_origins"):
                load_config(path)

    def test_rejects_invalid_originals_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.yaml"
            path.write_text(
                "application:\n  originals_directory: ../originals\n",
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "application.originals_directory"):
                load_config(path)

    def test_rejects_non_positive_document_storage_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.yaml"
            path.write_text(
                "application:\n  max_active_documents: 0\n",
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "application.max_active_documents"):
                load_config(path)

    def test_rejects_non_positive_session_ttl(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.yaml"
            path.write_text("auth:\n  session_ttl_seconds: 0\n", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "auth.session_ttl_seconds"):
                load_config(path)

    def test_rejects_localhost_lookalike_cors_origin(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.yaml"
            path.write_text(
                "api:\n  cors_origins:\n    - http://localhost.example.com\n",
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "api.cors_origins"):
                load_config(path)
