"""Independent parity run for the original and modular scoped Dense path."""
from __future__ import annotations

import argparse
from copy import deepcopy
from dataclasses import replace
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from sentence_transformers import SentenceTransformer

from evaluate import evaluate_queries, load_questions
from src.chunking.chunker import chunk_documents
from src.config import load_config
from src.embeddings.embedder import Embedder
from src.ingestion.loader import load_documents
from src.prompts.context_builder import build_context
from src.retrieval.document_retrieval import DenseDocumentRetriever, RetrievalRequest
from src.retrieval.retriever import Retriever
from src.vectordb.vector_store import PersistentVectorStore

ROOT = Path(__file__).resolve().parents[3]
MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
OWNER = "task10-parity-owner"


def original_search(config, factory, query, user_id, document_ids):
    # Sao chép đúng _retrieve và _create_vector_store ở HEAD trước refactor.
    embedder = factory(str(config["models"]["embedding"]))
    app = config["application"]
    store = PersistentVectorStore(
        storage_path=app["vector_storage_path"], metadata_path=app["vector_storage_path"],
        collection_name=app["vector_collection_name"], model_name=config["models"]["embedding"],
        vector_dimension=embedder.expected_dimension, backend="local",
    )
    try:
        vector = embedder.embed_query(query)
        return store.search_documents(vector, int(config["retrieval"]["top_k"]), user_id, document_ids)
    finally:
        store.close()


def index_corpus(config, factory):
    options = config["chunking"]
    chunks = chunk_documents(load_documents(str(ROOT / "data")), options["chunk_size"], options["chunk_overlap"], options["strategy"])
    scoped = [replace(chunk, user_id=OWNER, document_id=chunk.source, filename=chunk.source, chunk_index=i)
              for i, chunk in enumerate(chunks)]
    embedder = factory(MODEL)
    path = config["application"]["vector_storage_path"]
    store = PersistentVectorStore(path, config["application"]["vector_collection_name"], MODEL, embedder.expected_dimension, metadata_path=path)
    try:
        count = store.index_chunks(scoped, embedder.embed_texts([chunk.text for chunk in scoped]))
    finally:
        store.close()
    if count != len(scoped):
        raise AssertionError("Temporary index incomplete")
    return scoped


def describe(hits, threshold):
    filtered = Retriever(threshold).filter_hits(hits, 5)
    context = build_context(filtered, token_budget=1200)
    return {
        "hits": [{"chunk_id": hit["chunk_id"], "score": hit["score"],
                  "metadata": {key: value for key, value in hit.items() if key not in {"score", "text"}}} for hit in hits],
        "accepted": Retriever(threshold).is_answerable(hits),
        "filtered_chunk_ids": [hit["chunk_id"] for hit in filtered],
        "citations": [{"citation_id": citation.citation_id, "metadata": citation.metadata} for citation in context.citations],
    }


def evaluate(search, questions, documents, threshold):
    hits = {item["question"]: search(item["question"], OWNER, documents) for item in questions}

    class Index:
        def search(self, question, top_k):
            return hits[question]

    return evaluate_queries(Index(), questions, 5, threshold), {
        item["id"]: describe(hits[item["question"]], threshold) for item in questions
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    output = parser.parse_args().output
    if output.exists():
        raise FileExistsError(output)
    questions_path = ROOT / "tests/task10/v1/retrieval_questions.json"
    questions = load_questions(questions_path)
    if len(questions) != 12 or sum(item["type"] == "ground_truth" for item in questions) != 11:
        raise AssertionError("Unexpected question set")
    baseline = json.loads((ROOT / "results/embedding_evaluation_task10-v1-lumen-20261205-002.json").read_text(encoding="utf-8"))["models"][0]["run_configuration"]
    config = deepcopy(load_config())
    if (config["models"]["embedding"] != MODEL or config["chunking"] != baseline["chunking"]
            or config["retrieval"]["top_k"] != baseline["top_k"]
            or config["retrieval"]["min_score"] != baseline["min_score"]):
        raise AssertionError("Configuration differs from baseline")
    model = SentenceTransformer(MODEL, local_files_only=True)
    factory = lambda name: Embedder(name, model=model)
    with TemporaryDirectory(prefix="task10-dense-parity-") as temporary:
        config["application"]["vector_storage_path"] = temporary
        config["application"]["vector_collection_name"] = "task10_dense_parity"
        chunks = index_corpus(config, factory)
        documents = sorted({chunk.source for chunk in chunks})
        if len(chunks) != baseline["chunking_integrity"]["chunk_count"] or documents != ["KB-A_Lumen-Institute-Student-Handbook.md", "sample.txt"]:
            raise AssertionError("Corpus differs from baseline")
        old = lambda query, user, ids: original_search(config, factory, query, user, ids)
        adapter = DenseDocumentRetriever(config, factory)
        new = lambda query, user, ids: adapter.search(RetrievalRequest(query, user, tuple(ids), 5))
        old_metrics, old_details = evaluate(old, questions, documents, baseline["min_score"])
        new_metrics, new_details = evaluate(new, questions, documents, baseline["min_score"])
        comparisons = []
        for item in questions:
            key = item["id"]
            a, b = old_details[key], new_details[key]
            differences = [abs(x["score"] - y["score"]) for x, y in zip(a["hits"], b["hits"])]
            comparisons.append({"id": key, "original": a, "refactored": b,
                                "score_differences": differences, "max_score_difference": max(differences, default=0.0),
                                "identical": a == b})
        probes = []
        for user, selected in (("other-user", documents), (OWNER, ["not-selected"]), (OWNER, documents[:1])):
            a = old(questions[0]["question"], user, selected)
            b = new(questions[0]["question"], user, selected)
            probes.append({"user_id": user, "document_ids": selected, "identical": a == b,
                           "chunk_ids": [hit["chunk_id"] for hit in a],
                           "returned_document_ids": sorted({hit["document_id"] for hit in a})})
    result = {"run_id": output.stem, "model": MODEL, "chunk_count": len(chunks),
              "source_sha256": {name: hashlib.sha256((ROOT / "data" / name).read_bytes()).hexdigest() for name in documents},
              "questions": str(questions_path.relative_to(ROOT)), "top_k": 5, "min_score": baseline["min_score"],
              "original_metrics": old_metrics["metrics"], "refactored_metrics": new_metrics["metrics"],
              "metric_differences": {key: abs(value - new_metrics["metrics"][key]) for key, value in old_metrics["metrics"].items()},
              "comparison": comparisons, "filter_probes": probes,
              "original_out_of_scope": old_metrics["out_of_scope_results"],
              "refactored_out_of_scope": new_metrics["out_of_scope_results"]}
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as file:
        json.dump(result, file, ensure_ascii=False, indent=2)
    print(json.dumps({"run_id": result["run_id"], "metrics": result["original_metrics"],
                      "identical_queries": sum(row["identical"] for row in comparisons), "total_queries": len(comparisons),
                      "filter_probes": probes}))


if __name__ == "__main__":
    main()
