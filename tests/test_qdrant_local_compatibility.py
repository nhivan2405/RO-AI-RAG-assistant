import hashlib
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from qdrant_client import QdrantClient


LOCAL_STORAGE_SOURCE = os.getenv("QDRANT_LOCAL_COMPAT_SOURCE")


@unittest.skipUnless(
    LOCAL_STORAGE_SOURCE,
    "Set QDRANT_LOCAL_COMPAT_SOURCE to verify a copy of existing Local storage",
)
class QdrantLocalCompatibilityTest(unittest.TestCase):
    def test_existing_storage_opens_from_copy_without_changing_source(self):
        source = Path(LOCAL_STORAGE_SOURCE).resolve()
        self.assertTrue(source.is_dir())
        source_digest = _directory_digest(source)
        manifest_path = source / ".rag_collection_metadata.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

        with tempfile.TemporaryDirectory() as directory:
            storage_copy = Path(directory) / "qdrant_storage"
            shutil.copytree(source, storage_copy)
            client = QdrantClient(path=str(storage_copy))
            try:
                collections = client.get_collections().collections
                actual_names = {collection.name for collection in collections}
                self.assertEqual(actual_names, set(manifest))

                for collection_name, metadata in manifest.items():
                    info = client.get_collection(collection_name)
                    self.assertEqual(
                        info.config.params.vectors.size,
                        metadata["vector_dimension"],
                    )
                    self.assertIsNotNone(info.points_count)

                self.assertGreater(
                    client.get_collection("rag_app_minilm_v1").points_count,
                    0,
                )
            finally:
                client.close()

        self.assertEqual(_directory_digest(source), source_digest)


def _directory_digest(path: Path) -> str:
    digest = hashlib.sha256()
    for file_path in sorted(item for item in path.rglob("*") if item.is_file()):
        digest.update(file_path.relative_to(path).as_posix().encode("utf-8"))
        digest.update(file_path.read_bytes())
    return digest.hexdigest()
