"""Run advanced retrieval on the frozen corpus in disposable local storage."""
from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from sentence_transformers import SentenceTransformer

from evaluate import load_questions
from src.config import load_config
from src.embeddings.embedder import Embedder
from src.retrieval.advanced import AdvancedDocumentRetriever
from src.retrieval.bm25 import BM25DocumentRetriever, BM25Index
from src.retrieval.document_retrieval import DenseDocumentRetriever, RetrievalRequest
from src.retrieval.hybrid import HybridDocumentRetriever
from src.storage.models import DocumentStatus
from tests.task10.v1.benchmark_hybrid import stage_coverage
from tests.task10.v1.verify_dense_parity import ROOT, MODEL, OWNER, evaluate, index_corpus


def main() -> None:
    frozen = json.loads((ROOT / "results/task10_hybrid_20261205_004.json").read_text(encoding="utf-8"))
    questions = load_questions(ROOT / "tests/task10/v1/retrieval_questions.json")
    config = deepcopy(load_config())
    if (len(questions) != frozen["question_count"] or config["chunking"] != {"strategy": "recursive", "chunk_size": 700, "chunk_overlap": 100}
            or config["models"]["embedding"] != MODEL or config["retrieval"]["top_k"] != 5
            or config["retrieval"]["min_score"] != 0.5
            or any(hashlib.sha256((ROOT / "data" / name).read_bytes()).hexdigest() != digest
                   for name, digest in json.loads((ROOT / "results/task10_dense_parity_20261205_001.json").read_text(encoding="utf-8"))["source_sha256"].items())):
        raise AssertionError("Frozen benchmark inputs changed")
    model = SentenceTransformer(MODEL, local_files_only=True)
    factory = lambda name: Embedder(name, model=model)
    with TemporaryDirectory(prefix="task10-advanced-") as directory:
        config["application"]["vector_storage_path"] = directory
        config["application"]["vector_collection_name"] = "task10_advanced_evaluation"
        chunks = index_corpus(config, factory)
        if len(chunks) != frozen["chunk_count"]:
            raise AssertionError("Frozen chunk count changed")
        grouped = defaultdict(list)
        for chunk in chunks:
            grouped[chunk.document_id].append(chunk)
        hashes = json.loads((ROOT / "results/task10_dense_parity_20261205_001.json").read_text(encoding="utf-8"))["source_sha256"]
        index = BM25Index(directory)
        for document_id, group in grouped.items():
            index.replace_document(OWNER, document_id, hashes[document_id], group)

        class Storage:
            def get_document(self, document_id, user_id):
                if user_id != OWNER or document_id not in grouped:
                    return None
                return type("Record", (), {"sha256": hashes[document_id],
                                            "index_chunk_count": len(grouped[document_id]),
                                            "status": DocumentStatus.INDEXED})()

        dense = DenseDocumentRetriever(config, factory)
        base = HybridDocumentRetriever(dense, BM25DocumentRetriever(index), index, Storage(), 60)
        advanced = AdvancedDocumentRetriever(base, config["retrieval"]["multi_hop_limit"])
        documents = sorted(grouped)
        search = lambda q, u, ids: advanced.search(RetrievalRequest(q, u, tuple(ids), 5))
        timings = []
        for item in questions:
            start = perf_counter()
            search(item["question"], OWNER, documents)
            timings.append((perf_counter() - start) * 1000)
        measured, _ = evaluate(search, questions, documents, 0.5)
        coverage = {item["id"]: stage_coverage(item, search(item["question"], OWNER, documents), chunks, 0.5)
                    for item in questions if item["type"] == "ground_truth"}
        isolation = "not_rejected"
        try:
            search(questions[0]["question"], "other-user", documents)
        except LookupError:
            isolation = "rejected"
        result = {"run_id": "task10_advanced_20261206_003", "frozen_run_id": frozen["run_id"],
                  "frozen_dense_metrics": frozen["dense_metrics"], "frozen_hybrid_metrics": frozen["hybrid_metrics"],
                  "advanced_metrics": measured["metrics"], "coverage": coverage,
                  "latency_ms": {"mean": sum(timings) / len(timings), "max": max(timings)},
                  "out_of_scope": measured["out_of_scope_results"], "ownership_probe": isolation}
    output = ROOT / "results" / (result["run_id"] + ".json")
    with output.open("x", encoding="utf-8") as file:
        json.dump(result, file, ensure_ascii=False, indent=2)
    print(json.dumps({key: result[key] for key in ("run_id", "advanced_metrics", "latency_ms", "ownership_probe")}))


if __name__ == "__main__":
    main()
