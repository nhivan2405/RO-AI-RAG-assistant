"""Inspect retrieval and context coverage for an isolated Task 10 run."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from src.chunking.chunker import chunk_documents
from src.ingestion.loader import load_documents
from src.prompts.context_builder import build_context
from src.retrieval.retriever import Retriever


def corpus_chunks(run: dict) -> dict[str, str]:
    config = run["run_configuration"]
    chunking = config["chunking"]
    chunks = chunk_documents(
        load_documents(config["data_path"]),
        chunk_size=chunking["chunk_size"],
        chunk_overlap=chunking["chunk_overlap"],
        strategy=chunking["strategy"],
    )
    return {chunk.chunk_id: chunk.text for chunk in chunks}


def coverage(item: dict, ids: set[str], texts: dict[str, str]) -> dict:
    evidence = item["evidence"]
    matched = [any(excerpt["excerpt"] in texts[chunk_id] for chunk_id in ids) for excerpt in evidence]
    return {"covered": sum(matched), "total": len(matched), "matched": matched}


def diagnose(run: dict, questions: list[dict]) -> list[dict]:
    texts = corpus_chunks(run)
    by_id = {item["id"]: item for item in questions}
    settings = run["run_configuration"]
    retriever = Retriever(settings["min_score"])
    diagnostics = []
    for result in run["ground_truth_results"]:
        item = by_id[result["id"]]
        hits = [
            {"chunk_id": chunk_id, "text": texts[chunk_id], "score": score}
            for chunk_id, score in zip(result["retrieved_chunk_ids"], result["retrieved_scores"])
        ]
        filtered = retriever.filter_hits(hits, settings["top_k"])
        context = build_context(filtered, token_budget=1200)
        stages = {
            "raw_top_k": {hit["chunk_id"] for hit in hits},
            "above_threshold": {hit["chunk_id"] for hit in filtered},
            "context": {citation.metadata["chunk_id"] for citation in context.citations},
        }
        diagnostics.append({
            "id": result["id"],
            "top_score": result["top_score"],
            "stages": {name: coverage(item, ids, texts) for name, ids in stages.items()},
            "retrieved_chunk_ids": result["retrieved_chunk_ids"],
        })
    return diagnostics


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--result", type=Path, required=True)
    parser.add_argument("--questions", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = json.loads(args.result.read_text(encoding="utf-8"))
    questions = json.loads(args.questions.read_text(encoding="utf-8"))
    diagnostics = diagnose(result["models"][0], questions)
    with args.output.open("x", encoding="utf-8") as output:
        json.dump({"run_id": result["run_id"], "diagnostics": diagnostics}, output, ensure_ascii=False, indent=2)
    print(json.dumps({"run_id": result["run_id"], "question_count": len(diagnostics)}))


if __name__ == "__main__":
    main()
