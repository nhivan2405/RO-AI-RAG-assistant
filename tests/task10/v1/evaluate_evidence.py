"""Compare context coverage on the frozen corpus without external services."""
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
from src.prompts.context_builder import build_context
from src.retrieval.advanced import AdvancedDocumentRetriever
from src.retrieval.bm25 import BM25DocumentRetriever, BM25Index
from src.retrieval.document_retrieval import DenseDocumentRetriever, RetrievalRequest
from src.retrieval.hybrid import HybridDocumentRetriever
from src.retrieval.retriever import Retriever
from src.storage.models import DocumentStatus
from tests.task10.v1.verify_dense_parity import MODEL, OWNER, ROOT, evaluate, index_corpus


RUN_ID = "task10_evidence_20261206_001"


def _covered(item: dict, context, texts: dict[str, str]) -> int:
    selected = [texts[citation.metadata["chunk_id"]] for citation in context.citations]
    return sum(any(anchor["excerpt"] in text for text in selected) for anchor in item["evidence"])


def _verify_inputs(config: dict, questions: list[dict]) -> dict:
    frozen = json.loads((ROOT / "results/task10_advanced_20261206_003.json").read_text(encoding="utf-8"))
    parity = json.loads((ROOT / "results/task10_dense_parity_20261205_001.json").read_text(encoding="utf-8"))
    if (len(questions) != 12 or config["models"]["embedding"] != MODEL
            or config["retrieval"]["top_k"] != 5 or config["retrieval"]["min_score"] != .5
            or config["chunking"] != {"strategy": "recursive", "chunk_size": 700, "chunk_overlap": 100}
            or any(hashlib.sha256((ROOT / "data" / name).read_bytes()).hexdigest() != digest
                   for name, digest in parity["source_sha256"].items())):
        raise AssertionError("Frozen inputs changed")
    return frozen


def _run(config: dict, questions: list[dict], frozen: dict) -> dict:
    model = SentenceTransformer(MODEL, local_files_only=True)
    factory = lambda name: Embedder(name, model=model)
    with TemporaryDirectory(prefix="task10-evidence-") as directory:
        config["application"]["vector_storage_path"] = directory
        config["application"]["vector_collection_name"] = "task10_evidence_evaluation"
        chunks = index_corpus(config, factory)
        if len(chunks) != 18:
            raise AssertionError("Frozen corpus size changed")
        grouped: dict[str, list] = defaultdict(list)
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
        hybrid = HybridDocumentRetriever(dense, BM25DocumentRetriever(index), index, Storage(), 60)
        advanced = AdvancedDocumentRetriever(hybrid, config["retrieval"]["multi_hop_limit"])
        documents = sorted(grouped)
        search = lambda q, u, ids: advanced.search(RetrievalRequest(q, u, tuple(ids), 5))
        measured, _ = evaluate(search, questions, documents, .5)
        texts = {chunk.chunk_id: chunk.text for chunk in chunks}
        before = after = total = 0
        start = perf_counter()
        detail = {}
        for item in questions:
            if item["type"] != "ground_truth":
                continue
            filtered = Retriever(.5).filter_hits(search(item["question"], OWNER, documents), 5)
            old_context = build_context(filtered, token_budget=1200)
            new_context = build_context(filtered, token_budget=1200, question=item["question"])
            original, current = _covered(item, old_context, texts), _covered(item, new_context, texts)
            detail[item["id"]] = {"before": original, "after": current, "total": len(item["evidence"])}
            before += original
            after += current
            total += len(item["evidence"])
        elapsed = (perf_counter() - start) * 1000
    return {"run_id": RUN_ID, "frozen_run_id": frozen["run_id"],
            "retrieval_metrics": measured["metrics"], "frozen_retrieval_metrics": frozen["advanced_metrics"],
            "context_coverage": {"before": before, "after": after, "total": total},
            "context_evaluation_ms": elapsed, "detail": detail,
            "answer_accuracy": "not_measured"}


def main() -> None:
    output = ROOT / "results" / f"{RUN_ID}.json"
    if output.exists():
        raise FileExistsError(output)
    questions = load_questions(ROOT / "tests/task10/v1/retrieval_questions.json")
    config = deepcopy(load_config())
    frozen = _verify_inputs(config, questions)
    result = _run(config, questions, frozen)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({key: result[key] for key in ("run_id", "context_coverage", "retrieval_metrics", "context_evaluation_ms")}))


if __name__ == "__main__":
    main()
