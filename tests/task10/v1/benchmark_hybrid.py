"""Compare Dense and Hybrid over the unchanged Task 10 v1 corpus."""
from __future__ import annotations

import argparse
from collections import defaultdict
from copy import deepcopy
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from sentence_transformers import SentenceTransformer

from evaluate import load_questions
from src.config import load_config
from src.embeddings.embedder import Embedder
from src.prompts.context_builder import build_context
from src.retrieval.bm25 import BM25DocumentRetriever, BM25Index
from src.retrieval.document_retrieval import DenseDocumentRetriever, RetrievalRequest
from src.retrieval.hybrid import HybridDocumentRetriever
from src.retrieval.retriever import Retriever
from src.storage.models import DocumentStatus
from tests.task10.v1.verify_dense_parity import ROOT, MODEL, OWNER, evaluate, index_corpus


def stage_coverage(item, hits, chunks, threshold):
    texts = {chunk.chunk_id: chunk.text for chunk in chunks}
    filtered = Retriever(threshold).filter_hits(hits, 5)
    context = build_context(filtered, token_budget=1200)
    stages = (hits, filtered, [{"chunk_id": citation.metadata["chunk_id"]} for citation in context.citations])
    return {name: {"covered": sum(any(excerpt["excerpt"] in texts[hit["chunk_id"]] for hit in stage)
                                  for excerpt in item["evidence"]), "total": len(item["evidence"])}
            for name, stage in zip(("raw", "threshold", "context"), stages)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    output = parser.parse_args().output
    if output.exists():
        raise FileExistsError(output)
    questions = load_questions(ROOT / "tests/task10/v1/retrieval_questions.json")
    baseline = json.loads((ROOT / "results/task10_dense_parity_20261205_001.json").read_text(encoding="utf-8"))
    baseline_settings = json.loads((ROOT / "results/embedding_evaluation_task10-v1-lumen-20261205-002.json").read_text(encoding="utf-8"))["models"][0]["run_configuration"]
    config = deepcopy(load_config())
    if (config["retrieval"]["top_k"] != baseline["top_k"]
            or config["retrieval"]["min_score"] != baseline["min_score"]
            or config["chunking"] != baseline_settings["chunking"]
            or any(hashlib.sha256((ROOT / "data" / name).read_bytes()).hexdigest() != digest
                   for name, digest in baseline["source_sha256"].items())):
        raise AssertionError("Benchmark settings changed")
    model = SentenceTransformer(MODEL, local_files_only=True)
    factory = lambda name: Embedder(name, model=model)
    with TemporaryDirectory(prefix="task10-hybrid-") as directory:
        config["application"]["vector_storage_path"] = directory
        config["application"]["vector_collection_name"] = "task10_hybrid_evaluation"
        chunks = index_corpus(config, factory)
        if len(chunks) != 18:
            raise AssertionError("Benchmark corpus changed")
        grouped = defaultdict(list)
        for chunk in chunks:
            grouped[chunk.document_id].append(chunk)
        index = BM25Index(directory)
        for document_id, group in grouped.items():
            index.replace_document(OWNER, document_id, baseline["source_sha256"][document_id], group)

        class Storage:
            def get_document(self, document_id, user_id):
                if user_id != OWNER or document_id not in grouped:
                    return None
                return type("Record", (), {"sha256": baseline["source_sha256"][document_id],
                                            "index_chunk_count": len(grouped[document_id]), "status": DocumentStatus.INDEXED})()

        dense = DenseDocumentRetriever(config, factory)
        hybrid = HybridDocumentRetriever(
            dense, BM25DocumentRetriever(index, config["retrieval"]["bm25_k1"], config["retrieval"]["bm25_b"]),
            index, Storage(), config["retrieval"]["rrf_k"],
        )
        documents = sorted(grouped)
        dense_search = lambda q, u, ids: dense.search(RetrievalRequest(q, u, tuple(ids), 5))
        hybrid_search = lambda q, u, ids: hybrid.search(RetrievalRequest(q, u, tuple(ids), 5))
        dense_eval, dense_details = evaluate(dense_search, questions, documents, baseline["min_score"])
        hybrid_eval, hybrid_details = evaluate(hybrid_search, questions, documents, baseline["min_score"])
        rows = []
        for item in questions:
            identifier = item["id"]
            a, b = dense_details[identifier], hybrid_details[identifier]
            rows.append({"id": identifier, "dense_ids": [hit["chunk_id"] for hit in a["hits"]],
                         "hybrid_ids": [hit["chunk_id"] for hit in b["hits"]],
                         "dense_coverage": stage_coverage(item, dense_search(item["question"], OWNER, documents), chunks, baseline["min_score"]),
                         "hybrid_coverage": stage_coverage(item, hybrid_search(item["question"], OWNER, documents), chunks, baseline["min_score"]),
                         "dense_accepted": a["accepted"], "hybrid_accepted": b["accepted"]})
    result = {"run_id": output.stem, "source_run_id": baseline["run_id"], "chunk_count": len(chunks),
              "question_count": len(questions), "settings": config["retrieval"],
              "dense_metrics": dense_eval["metrics"], "hybrid_metrics": hybrid_eval["metrics"],
              "dense_out_of_scope": dense_eval["out_of_scope_results"],
              "hybrid_out_of_scope": hybrid_eval["out_of_scope_results"], "per_query": rows}
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as file:
        json.dump(result, file, ensure_ascii=False, indent=2)
    print(json.dumps({"run_id": result["run_id"], "dense": result["dense_metrics"], "hybrid": result["hybrid_metrics"]}))


if __name__ == "__main__":
    main()
