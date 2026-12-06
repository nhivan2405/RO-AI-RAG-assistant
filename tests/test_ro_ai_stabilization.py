"""Targeted regression checks for routing, arithmetic and cited summaries."""
from __future__ import annotations

import unittest

from src.chat.calculator import calculate, extract_calculation_expression
from src.chat.learning import resolve_learning_plan
from src.chat.service import (
    GENERATION_FAILURE_MESSAGE,
    _generated_message,
)
from src.llm.claim_validation import confirmed_unsupported_claims
from src.prompts.context_builder import Citation, ContextBundle


SOURCE = (
    "IPv4 uses 32 bits. Subnet count = 2^(27-24) = 8. "
    "A /27 has 32 addresses; 30 usable. TCP is reliable. "
    "UDP is connectionless. 16 is another example."
)


class StabilizationTest(unittest.TestCase):
    def test_calculation_routing(self):
        cases = (
            ("Tính thời gian 12000 bit trên 2 Mbps", None),
            ("Tính 2^(27-24)", "2^(27-24)"),
            ("Tính 1/0", "1/0"),
        )
        for question, expected in cases:
            with self.subTest(question=question):
                self.assertEqual(extract_calculation_expression(question), expected)
        self.assertEqual(calculate("2^(27-24)"), "8")

    def test_preserve_question_topic(self):
        question = "Chia mạng /24 thành /27 được bao nhiêu mạng con? Giải thích công thức."
        self.assertEqual(resolve_learning_plan(question, None, []).topic, question)
        self.assertEqual(resolve_learning_plan("Giải thích TCP", None, []).topic, "TCP")

    def test_grounded_claims(self):
        cases = (
            ("2^(27-24)=2^3=8 [1]", False),
            ("27 - 24 = 3 [1]. 2^3 = 8 [1].", False),
            ("Số mạng con: `2^(27-24)=2^3=8` [1]", False),
            ("2^(27-24) = 16 [1]", True),
            ("2^(27-24)=2^4=8 [1]", True),
            ("2^(29-24)=32 [1]", True),
            ("IPv4 có 32 bit, /27 có 30 địa chỉ usable [1].", False),
            ("IPv4 có 99 bit, /27 có 30 địa chỉ usable [1].", True),
            ("IPv4 32 bit. /27 có 30 địa chỉ. [1]", False),
            ("1. IPv4 32 bit [1]\n2. TCP đáng tin cậy [1]", False),
            ("Ngoại lệ: miễn trừ cho sinh viên [1]", True),
            ("IPv4 32 bit. [1] TCP đáng tin cậy [1].", False),
            ("**1.** IPv4 32 bit [1]\n### 2. TCP [1]", False),
            ("IPv4 32 bit. TCP đáng tin cậy [1]", False),
            ("24 = 27 [1]", True),
        )
        citations = [{"citation_id": 1, "excerpt": SOURCE}]
        for answer, rejected in cases:
            with self.subTest(answer=answer):
                self.assertEqual(confirmed_unsupported_claims(answer, citations), rejected)

    def test_source_specific_claims(self):
        cases = (
            ("NET-RAG-103-2026 [1]", False, ("Reference code: NET-RAG-103-2026",)),
            ("Học phí 58 [2], học bổng 50% [1]", True, ("Học phí 58", "Học bổng 50%")),
            ("Học phí 58 [1], học bổng 50% [2]", False, ("Học phí 58", "Học bổng 50%")),
            ("58 * 50% = 29 [1]", False, ("Học phí 58, giảm 50% áp dụng cho học phí.",)),
            ("58 * 50% = 30 [1]", True, ("Học phí 58, giảm 50% áp dụng cho học phí; 30 chỗ.",)),
            ("2 - 5 = -3 [1]", False, ("Difference = 2 - 5 = -3.",)),
            ("2 - 5 = 3 [1]", True, ("Difference = 2 - 5 = -3.",)),
        )
        for answer, rejected, sources in cases:
            citations = [
                {"citation_id": index, "excerpt": text}
                for index, text in enumerate(sources, start=1)
            ]
            with self.subTest(answer=answer):
                self.assertEqual(confirmed_unsupported_claims(answer, citations), rejected)

    def test_grouped_currency_calculation(self):
        for rate in (10, 25, 50, 75, 100):
            citations = [
                {"citation_id": 1, "excerpt": "Honors tuition is 58,000,000 VND."},
                {"citation_id": 2, "excerpt": f"Beacon Scholarship covers {rate}% of tuition."},
            ]
            discount = 58_000_000 * rate // 100
            remaining = 58_000_000 - discount
            for amount, expression in (
                (discount, f"58,000,000 * {rate}%"),
                (remaining, f"58,000,000 - (58,000,000 * {rate}%)"),
            ):
                with self.subTest(rate=rate, expression=expression):
                    answer = f"{expression} = {amount:,} VND. [1][2]"
                    self.assertFalse(confirmed_unsupported_claims(answer, citations))
                    wrong = f"{expression} = {amount + 1:,} VND [1][2]"
                    self.assertTrue(confirmed_unsupported_claims(wrong, citations))

    def test_generation_and_rejection(self):
        citations = [{"citation_id": 1, "excerpt": SOURCE[:40], "chunk_id": "c1"}]
        context = ContextBundle("[1] " + SOURCE, (Citation(1, {}, SOURCE),), 50)
        cases = (
            ("2^(27-24)=2^3=8 [1]", False),
            ("2^(27-24)=16 [1]", True),
            ("TCP [9]", True),
            ("TCP", True),
            ("IPv4 32 bit, /27 có 30 địa chỉ [1]", False),
        )
        for answer, rejected in cases:
            with self.subTest(answer=answer):
                result = _generated_message("test", answer, citations, "document", 1, context)
                self.assertEqual(result.content == GENERATION_FAILURE_MESSAGE, rejected)


if __name__ == "__main__":
    unittest.main()
