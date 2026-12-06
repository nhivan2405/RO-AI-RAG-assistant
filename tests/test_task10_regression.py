"""Task 10 baseline diagnostics without live models or API calls."""
import json
from pathlib import Path
import unittest

from evaluate import load_questions
from src.chat.calculator import calculate
from src.chat.learning import prepare_evidence
from src.chat.service import _generated_message
from src.chunking.chunker import chunk_documents
from src.ingestion.loader import load_documents
from src.prompts.context_builder import build_context
from tests.task10.v1.diagnose import coverage


ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "tests" / "task10" / "v1" / "questions.json"


class Task10BaselineTest(unittest.TestCase):
    def test_ground_truth_anchors_are_exact_and_unique(self):
        questions = load_questions(DATASET)
        self.assertEqual(len({item["id"] for item in questions}), len(questions))
        for item in questions:
            source = (ROOT / item["source"]).read_text(encoding="utf-8")
            if item["type"] == "ground_truth":
                with self.subTest(item=item["id"]):
                    self.assertEqual(source.count(item["expected_anchor"]), 1)
                    self.assertFalse(item["expected_refusal"])
                    self.assertIsNone(item["page"])
                    for evidence in item["evidence"]:
                        self.assertEqual(source.count(evidence["excerpt"]), 1)
                        self.assertIn(f"## {evidence['section']}", source)

    def test_missing_room_price_has_no_claimed_answer(self):
        coverage = json.loads((DATASET.parent / "coverage.json").read_text(encoding="utf-8"))
        question = next(item for item in load_questions(DATASET) if item["id"] == "T10-MISSING-SINGLE-ROOM")
        self.assertIsNone(question["expected_answer"])
        self.assertTrue(question["expected_refusal"])
        self.assertEqual(coverage["missing_scenarios"][0]["id"], question["id"])

    def test_retrieval_labels_cover_all_source_excerpts(self):
        questions = load_questions(DATASET.parent / "retrieval_questions.json")
        chunks = chunk_documents(load_documents(str(ROOT / "data")), 700, 100, "recursive")
        texts = {chunk.chunk_id: chunk.text for chunk in chunks}
        for item in questions:
            if item["type"] != "ground_truth":
                continue
            with self.subTest(item=item["id"]):
                ids = set(item["relevant_chunk_ids"])
                self.assertTrue(ids.issubset(texts))
                result = coverage(item, ids, texts)
                self.assertEqual(result["covered"], result["total"])
                self.assertNotIn(item["id"], {"T10-FOLLOWUP-HONORS", "T10-SUMMARY-COVERAGE"})

    def test_stage_diagnostic_requires_all_excerpts(self):
        item = {"evidence": [{"excerpt": "base"}, {"excerpt": "exception"}]}
        result = coverage(item, {"a"}, {"a": "base", "b": "exception"})
        self.assertEqual(result["matched"], [True, False])

    def test_retrieval_threshold_can_drop_a_known_evidence_chunk(self):
        config = {"retrieval": {"min_score": 0.5, "top_k": 5}, "prompts": {"context_token_budget": 1200}}
        evidence = {"chunk_id": "verified", "text": "Known condition", "score": 0.49}
        context, filtered = prepare_evidence("qa", [evidence], config)
        self.assertEqual(filtered, [])
        self.assertEqual(context.text, "")

    def test_context_budget_can_omit_required_second_section(self):
        hits = [
            {"chunk_id": "condition", "text": "Standard condition", "score": 0.9},
            {"chunk_id": "exception", "text": "Honors exception", "score": 0.8},
        ]
        context = build_context(hits, token_budget=3)
        self.assertEqual([item.metadata["chunk_id"] for item in context.citations], ["condition"])

    def test_ordered_summary_evidence_includes_later_chunks(self):
        config = {"retrieval": {"min_score": 0.5, "top_k": 5}, "prompts": {"context_token_budget": 1200}}
        ordered = [{"chunk_id": f"c{index}", "text": f"Section {index}"} for index in range(41)]
        _, considered = prepare_evidence("summary", ordered, config, ordered)
        self.assertEqual(len(considered), 41)
        self.assertIn("c40", {hit["chunk_id"] for hit in considered})

    def test_citation_id_checks_numerical_claim(self):
        message = _generated_message("conversation", "Unsupported 2026 claim [1]", [
            {"citation_id": 1, "excerpt": "Unrelated text", "document_id": "doc"}
        ], "document")
        self.assertEqual(message.citations, [])
        self.assertNotIn("2026", message.content)

    def test_comma_normalization_preserves_decimal_meaning(self):
        self.assertEqual(calculate("1,5 * 2"), "3")


if __name__ == "__main__":
    unittest.main()
