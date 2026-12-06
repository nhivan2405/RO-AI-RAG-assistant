"""Focused non-live evidence and answer checks."""
import unittest
from types import SimpleNamespace
from time import perf_counter
from unittest.mock import Mock, patch

from src.chat.calculator import CalculationError, calculate
from src.chat.evidence_assessment import assess_evidence, evidence_guidance
from src.chat.grounded_calculation import calculate_from_evidence
from src.chat.service import ChatService, GENERATION_FAILURE_MESSAGE, _generated_message
from src.llm.claim_validation import confirmed_unsupported_claims, unsupported_literals
from src.llm.citation_repair import is_attribution_only_error, preserves_non_citation_text
from src.llm.gemini import build_grounded_prompt, generate_grounded_answer
from src.llm.gemini import OutOfContextCitationError
from src.prompts.context_builder import Citation, ContextBundle, build_context
from src.retrieval.retriever import FALLBACK_MESSAGE
from tests.test_chat import ChatServiceTest, FakeVectorStore


class EvidenceAssemblyTest(unittest.TestCase):
    def test_multi_part_and_document_diversity_preserve_citation_ids(self):
        hits = [
            {"chunk_id": "a", "document_id": "one", "score": .99, "text": "Điều kiện chuẩn"},
            {"chunk_id": "b", "document_id": "one", "score": .98, "text": "Điều kiện chuẩn thêm"},
            {"chunk_id": "c", "document_id": "two", "score": .80, "text": "Ngoại lệ học bổng"},
        ]
        context = build_context(hits, token_budget=9, question="Điều kiện chuẩn? Ngoại lệ học bổng?")
        self.assertEqual([item.metadata["chunk_id"] for item in context.citations], ["a", "c"])
        self.assertEqual([item.citation_id for item in context.citations], [1, 2])

    def test_context_omission_is_not_disguised_as_full_coverage(self):
        hits = [{"chunk_id": str(index), "score": 1, "text": "very long section"} for index in range(5)]
        self.assertLess(len(build_context(hits, token_budget=8).citations), len(hits))

    def test_conflict_and_partial_prompts_require_cited_uncertainty(self):
        context = ContextBundle("[1] rule A", (Citation(1, {}, "rule A"),), 3)
        prompt = build_grounded_prompt("Rule A or B?", context)
        self.assertIn("mâu thuẫn", prompt)
        self.assertIn("một phần câu hỏi", prompt)
        self.assertIn("sửa đổi", prompt)

    def test_partial_and_insufficient_are_lexical_signals_only(self):
        context = ContextBundle("[1] Điều kiện chuẩn", (Citation(1, {}, "Điều kiện chuẩn"),), 4)
        assessment = assess_evidence("Điều kiện chuẩn? Ngoại lệ học bổng?", context)
        self.assertEqual(assessment.status, "partial")
        self.assertEqual(len(assessment.unmatched_parts), 1)
        self.assertIn("Kiểm tra từng vế", evidence_guidance(assessment))
        self.assertEqual(assess_evidence("Unknown?", ContextBundle("", (), 0)).status, "insufficient")

    def test_conflicting_labeled_values_are_only_a_signal(self):
        context = ContextBundle("[1] Fee: 20\n[2] Fee: 25", (
            Citation(1, {}, "Fee: 20"), Citation(2, {}, "Fee: 25")), 6)
        assessment = assess_evidence("Fee?", context)
        self.assertTrue(assessment.possible_conflict)
        self.assertIn("không suy diễn hiệu lực", evidence_guidance(assessment))

    def test_counter_callback_enforces_model_compatible_budget_when_provided(self):
        hits = [{"chunk_id": "a", "score": .9, "text": "one two"}]
        self.assertEqual(len(build_context(hits, token_budget=3).citations), 1)
        self.assertEqual(len(build_context(hits, token_budget=3, token_counter=lambda text: len(text)).citations), 0)


class GroundedCalculationTest(unittest.TestCase):
    def test_decimal_percent_and_multi_step(self):
        self.assertEqual(calculate("(1,5 + 2,5) * 25%"), "1")
        self.assertEqual(calculate("1.500.000,5 * 2"), "3000001")

    def test_operands_must_occur_in_current_citations(self):
        context = ContextBundle("[1] 1,5 credits with 25% discount", (
            Citation(1, {"chunk_id": "a"}, "1,5 credits with 25% discount"),
        ), 8)
        citations = [{"citation_id": 1, "excerpt": "1,5 credits with 25% discount"}]
        result, used = calculate_from_evidence("1,5 * 25%", context, citations)
        self.assertEqual(result, "0.375")
        self.assertEqual([item["citation_id"] for item in used], [1])
        with self.assertRaises(CalculationError):
            calculate_from_evidence("1,5 * 99%", context, citations)
        unit_result, _ = calculate_from_evidence("1,5 credits * 25%", context, citations)
        self.assertEqual(unit_result, "0.375 credits")

    def test_transmission_delay_accepts_grouped_source_operand_and_rejects_wrong_result(self):
        excerpt = (
            "Transmission delay = Packet size in bits / Transmission rate in bits per second. "
            "A packet contains 12,000 bits and is transmitted over a 2,000,000 bps link. "
            "Transmission delay = 0.006 seconds."
        )
        context = ContextBundle(
            "[1] " + excerpt, (Citation(1, {"chunk_id": "network-1"}, excerpt),), 40
        )
        citations = [{"citation_id": 1, "excerpt": excerpt}]
        result, used = calculate_from_evidence("12000 / 2000000", context, citations)
        self.assertEqual(result, "0.006")
        self.assertEqual([item["citation_id"] for item in used], [1])
        self.assertFalse(confirmed_unsupported_claims(
            "Transmission delay: 12,000 bits / 2,000,000 bps = 0.006 seconds [1]",
            citations,
        ))
        self.assertTrue(confirmed_unsupported_claims(
            "Transmission delay: 12,000 bits / 2,000,000 bps = 0.007 seconds [1]",
            citations,
        ))

    def test_transmission_delay_rejects_unrelated_operands(self):
        excerpt = (
            "Packet size is 12,000 bits. A separate unrelated sample uses 2,000,000 bps."
        )
        context = ContextBundle(
            "[1] " + excerpt, (Citation(1, {}, excerpt),), 20
        )
        with self.assertRaises(CalculationError):
            calculate_from_evidence(
                "12000 / 2000000", context, [{"citation_id": 1, "excerpt": excerpt}]
            )

    def test_unit_conversion_requires_sourced_measure_and_conversion_factor(self):
        excerpt = "The reference defines 1 km = 1000 m. The route measures 2 km."
        context = ContextBundle("[1] " + excerpt, (Citation(1, {}, excerpt),), 12)
        citations = [{"citation_id": 1, "excerpt": excerpt}]
        result, used = calculate_from_evidence("2 km to m", context, citations)
        self.assertEqual(result, "2000 m")
        self.assertEqual([item["citation_id"] for item in used], [1])
        self.assertFalse(unsupported_literals("2 km to m = 2000 m [1]", citations))
        self.assertTrue(unsupported_literals("2 km to m = 2001 m [1]", citations))

    def test_unit_conversion_rejects_missing_factor_or_unrelated_value(self):
        excerpt = "The route measures 2 km. A separate reference says 1 mile = 1609 m."
        context = ContextBundle("[1] " + excerpt, (Citation(1, {}, excerpt),), 12)
        citations = [{"citation_id": 1, "excerpt": excerpt}]
        with self.assertRaises(CalculationError):
            calculate_from_evidence("2 km to m", context, citations)

    def test_literal_claim_check_is_conservative(self):
        self.assertFalse(unsupported_literals("Code NET-RAG-103-2026 [1]", [
            {"excerpt": "NET-RAG-103-2026"}]))
        self.assertTrue(unsupported_literals("Code NET-RAG-103-2027 [1]", [
            {"excerpt": "NET-RAG-103-2026"}]))
        message = _generated_message("c", "Value 2027 [1]", [
            {"citation_id": 1, "excerpt": "Value 2026"}], "document")
        self.assertEqual(message.content, GENERATION_FAILURE_MESSAGE)

    def test_wrong_mapping_and_fabricated_exception_are_rejected(self):
        citations = [{"citation_id": 1, "excerpt": "Tuition 100"},
                     {"citation_id": 2, "excerpt": "Discount 20%"}]
        context = ContextBundle("[1] Tuition 100\n[2] Discount 20%", (
            Citation(1, {}, "Tuition 100"), Citation(2, {}, "Discount 20%")), 7)
        for answer in ("Discount 20% [1]; Tuition 100 [2]",
                       "Tuition 100 except Honors [1]", "Tuition 100 for Honors students [1]",
                       "Tuition 100 [1] [99]"):
            with self.subTest(answer=answer):
                mode = "strict" if "for Honors students" in answer else "advisory"
                message = _generated_message(
                    "c", answer, citations, "document", context=context,
                    claim_validation_mode=mode,
                )
                self.assertEqual(message.content, GENERATION_FAILURE_MESSAGE)

    def test_unrelated_operands_and_unit_are_rejected(self):
        context = ContextBundle("[1] 100 applicants [2] 20% credits", (
            Citation(1, {}, "100 applicants"), Citation(2, {}, "20% credits")), 7)
        citations = [{"citation_id": 1, "excerpt": "100 applicants"},
                     {"citation_id": 2, "excerpt": "20% credits"}]
        with self.assertRaises(CalculationError):
            calculate_from_evidence("100 credits * 20%", context, citations)

    def test_cross_chunk_relation_must_name_the_target(self):
        context = ContextBundle("[1] Tuition 100 credits [2] 20% discount applies to Tuition", (
            Citation(1, {}, "Tuition 100 credits"),
            Citation(2, {}, "20% discount applies to Tuition")), 12)
        citations = [{"citation_id": item.citation_id, "excerpt": item.excerpt} for item in context.citations]
        result, used = calculate_from_evidence("100 credits * 20%", context, citations)
        self.assertEqual(result, "20 credits")
        self.assertEqual(len(used), 2)
        unrelated = ContextBundle("[1] 100 students enrollment [2] 20% discount for students", (
            Citation(1, {}, "100 students enrollment"),
            Citation(2, {}, "20% discount for students")), 10)
        sources = [{"citation_id": item.citation_id, "excerpt": item.excerpt} for item in unrelated.citations]
        with self.assertRaises(CalculationError):
            calculate_from_evidence("100 students * 20%", unrelated, sources)

    def test_derived_result_needs_explicit_grounded_equation(self):
        sources = [{"citation_id": 1, "excerpt": "Honors tuition 58,000,000 VND"},
                   {"citation_id": 2, "excerpt": "Scholarship covers 50% of tuition"}]
        self.assertFalse(unsupported_literals("58,000,000 - (58,000,000 * 50%) = 29,000,000 [1][2]", sources))
        self.assertTrue(unsupported_literals("29,000,000 [1][2]", sources))
        self.assertTrue(unsupported_literals("58,000,000 * 50% = 30,000,000 [1][2]", sources))
        unrelated = [{"citation_id": 1, "excerpt": "Honors tuition 58,000,000 VND"},
                     {"citation_id": 2, "excerpt": "Scholarship covers 50% of housing"}]
        self.assertTrue(unsupported_literals("58,000,000 * 50% = 29,000,000 [1][2]", unrelated))


class ScopedAnswerTest(ChatServiceTest):
    def _large_summary_document(self, count):
        document = self._indexed_document("guarded-summary.txt", b"summary")
        self.storage.repository.mark_indexed(document.id, self.user.id, count)
        document = self.storage.get_document(document.id, self.user.id)
        hits = [self._hit(document, f"Section_{index} evidence") for index in range(count)]
        for index, hit in enumerate(hits):
            hit["chunk_id"] = f"{document.id}:c{index}"
        FakeVectorStore.document_hits = hits
        return document

    def _two_source_summary_document(self):
        document = self._indexed_document("citation-repair-summary.txt", b"synthetic summary")
        self.storage.repository.mark_indexed(document.id, self.user.id, 2)
        document = self.storage.get_document(document.id, self.user.id)
        excerpts = (
            "Subnetting formula 2^(27 - 24) = 8 subnets.",
            "Transmission delay: 12000 bits / 2000000 bps = 0.006 seconds. "
            "Document reference code is NET-RAG-103-2026.",
        )
        hits = [self._hit(document, excerpt) for excerpt in excerpts]
        hits[0]["section"] = "Subnetting"
        hits[1]["section"] = "Transmission and document reference"
        for index, hit in enumerate(hits):
            hit["chunk_id"] = f"{document.id}:c{index}"
        FakeVectorStore.document_hits = [
            {key: value for key, value in hit.items() if key != "score"}
            for hit in hits
        ]
        return document

    def _run_summary_with_responses(self, document, responses):
        calls = []
        pending = iter(responses)

        def generate(question, context):
            calls.append((question, context))
            return next(pending)

        self.service.answer_generator = generate
        result = self.service.ask(
            self.user.id, "Tóm tắt toàn bộ tài liệu này.", [document.id]
        )
        return result.assistant_message, calls

    def test_summary_accepts_correct_multi_source_citations_without_repair(self):
        document = self._two_source_summary_document()
        answer = (
            "There are 8 subnets [1]. Delay is 0.006 seconds [2]. "
            "Document reference code is NET-RAG-103-2026 [2]."
        )

        message, calls = self._run_summary_with_responses(document, [answer])

        self.assertIn("There are 8 subnets [1]", message.content)
        self.assertEqual(len(calls), 1)
        self.assertEqual(
            {item["citation_id"] for item in message.citations}, {1, 2}
        )

    def test_summary_repairs_valid_but_misattributed_citations_once(self):
        document = self._two_source_summary_document()
        incorrect = (
            "There are 8 subnets [1]. Delay is 0.006 seconds [1]. "
            "Document reference code is NET-RAG-103-2026 [1]."
        )
        corrected = incorrect.replace(
            "Delay is 0.006 seconds [1]", "Delay is 0.006 seconds [2]"
        ).replace("NET-RAG-103-2026 [1]", "NET-RAG-103-2026 [2]")

        message, calls = self._run_summary_with_responses(
            document, [incorrect, corrected]
        )

        self.assertIn("Delay is 0.006 seconds [2]", message.content)
        self.assertIn("NET-RAG-103-2026 [2]", message.content)
        self.assertEqual(len(calls), 2)
        self.assertIn("ÁNH XẠ CITATION HIỆN TẠI BEGIN", calls[1][0])
        self.assertIn("[2] Transmission delay", calls[1][0])

    def test_summary_attribution_classifier_requires_valid_source_for_each_claim(self):
        context = ContextBundle(
            "[1] subnet formula\n[2] delay and reference",
            (
                Citation(1, {}, "Number of subnets = 2^(27 - 24) = 8."),
                Citation(2, {}, "Delay = 12000 / 2000000 = 0.006 seconds. Reference NET-RAG-103-2026."),
            ),
            16,
        )
        mismatched = (
            "There are 8 subnets [1]. Delay is 0.006 seconds [1]. "
            "Reference is NET-RAG-103-2026 [1]."
        )
        fabricated = mismatched.replace("0.006", "9.9")
        invalid_id = "There are 8 subnets [99]."

        self.assertTrue(is_attribution_only_error(mismatched, context))
        self.assertFalse(is_attribution_only_error(fabricated, context))
        self.assertFalse(is_attribution_only_error(invalid_id, context))
        self.assertFalse(preserves_non_citation_text(mismatched, fabricated))

    def test_summary_does_not_repair_unsupported_numerical_claim(self):
        document = self._two_source_summary_document()
        unsupported = (
            "There are 8 subnets [1]. Delay is 9.9 seconds [1]. "
            "Document reference code is NET-RAG-103-2026 [1]."
        )

        message, calls = self._run_summary_with_responses(document, [unsupported])

        self.assertEqual(message.content, GENERATION_FAILURE_MESSAGE)
        self.assertEqual(len(calls), 1)

    def test_summary_does_not_repair_invalid_citation_ids(self):
        document = self._two_source_summary_document()
        invalid = "There are 8 subnets [99]."

        message, calls = self._run_summary_with_responses(document, [invalid])

        self.assertEqual(message.content, GENERATION_FAILURE_MESSAGE)
        self.assertEqual(len(calls), 1)

    def test_summary_repair_with_changed_claim_falls_back(self):
        document = self._two_source_summary_document()
        incorrect = (
            "There are 8 subnets [1]. Delay is 0.006 seconds [1]. "
            "Document reference code is NET-RAG-103-2026 [1]."
        )
        changed = incorrect.replace(
            "Delay is 0.006 seconds", "Delay is 9.9 seconds"
        ).replace("NET-RAG-103-2026 [1]", "NET-RAG-103-2026 [2]")

        message, calls = self._run_summary_with_responses(
            document, [incorrect, changed]
        )

        self.assertEqual(message.content, GENERATION_FAILURE_MESSAGE)
        self.assertEqual(message.citations, [])
        self.assertEqual(len(calls), 2)

    def test_grouped_citations_recover_once_and_revalidate_summary(self):
        document = self._large_summary_document(6)
        self.config["retrieval"]["top_k"] = 10
        evidence = (
            "IPv4 subnet count uses 2^(27-24) = 8.",
            "Transmission delay equals packet size divided by transmission rate; "
            "12000 / 2000000 = 0.006 seconds.",
            "Packet size is 12,000 bits.",
            "Transmission rate is 2,000,000 bps.",
            "Document reference code is NET-RAG-103-2026.",
            "RAG combines information retrieval with text generation.",
        )
        FakeVectorStore.document_hits = [
            {**hit, "text": text}
            for hit, text in zip(FakeVectorStore.document_hits, evidence)
        ]
        context = build_context(FakeVectorStore.document_hits, 1200, preserve_order=True)
        captured = (
            "Tài liệu này bao gồm các nội dung chính sau:\n"
            "* Cách tính số lượng subnet IPv4 bằng công thức $2^{(27-24)} = 8$ [1].\n"
            "* Độ trễ truyền dẫn tính bằng kích thước gói tin chia cho tốc độ truyền [2].\n"
            "* Ví dụ với gói tin 12.000 bit và tốc độ 2.000.000 bps, kết quả độ trễ "
            "truyền dẫn là 0,006 giây [3, 4].\n"
            "* Mã tham chiếu là NET-RAG-103-2026 [5].\n"
            "* RAG kết hợp truy xuất thông tin với sinh văn bản [6].\n\n"
            "Lưu ý: đây chỉ là tóm tắt nội dung được đề cập, không bao quát toàn bộ tài liệu."
        )
        corrected = captured.replace("[3, 4]", "[2] [3] [4]")
        self.assertFalse(
            confirmed_unsupported_claims(
                corrected,
                [{"citation_id": item.citation_id, "excerpt": item.excerpt}
                 for item in context.citations],
            ),
            repr([(item.citation_id, item.excerpt) for item in context.citations]),
        )

        message, calls = self._run_summary_with_responses(document, [captured, corrected])

        self.assertIn("[2] [3] [4]", message.content)
        self.assertEqual(len(calls), 2)
        self.assertIn("citation nhiều nguồn", calls[1][0])

    def test_grouped_citation_recovery_rejects_wrong_calculation(self):
        document = self._large_summary_document(6)
        self.config["retrieval"]["top_k"] = 10
        evidence = (
            "IPv4 subnet count uses 2^(27-24) = 8.",
            "Transmission delay equals packet size divided by transmission rate; "
            "12000 / 2000000 = 0.006 seconds.",
            "Packet size is 12,000 bits.",
            "Transmission rate is 2,000,000 bps.",
            "Document reference code is NET-RAG-103-2026.",
            "RAG combines information retrieval with text generation.",
        )
        FakeVectorStore.document_hits = [
            {**hit, "text": text}
            for hit, text in zip(FakeVectorStore.document_hits, evidence)
        ]
        malformed = (
            "Subnets are 8 [1]. Delay is 0.006 seconds [2]. "
            "12,000 / 2,000,000 = 0.007 seconds [3, 4]. "
            "Reference NET-RAG-103-2026 [5]. RAG combines retrieval and generation [6]."
        )
        still_wrong = malformed.replace("[3, 4]", "[2] [3] [4]")

        message, calls = self._run_summary_with_responses(document, [malformed, still_wrong])

        self.assertEqual(message.content, GENERATION_FAILURE_MESSAGE)
        self.assertEqual(message.citations, [])
        self.assertEqual(len(calls), 2)

    def test_short_summary_accepts_list_format_and_rejects_unsupported_number(self):
        document = self._indexed_document("short-summary.txt", b"short")
        hit = self._hit(document, "The document explains academic procedures and scope.")
        FakeVectorStore.document_hits = [{key: value for key, value in hit.items() if key != "score"}]
        self.service.answer_generator = lambda question, context: (
            "1. Summary of academic procedures [1]\n2. Summary of document scope [1]"
        )

        accepted = self.service.ask(self.user.id, "Tóm tắt tài liệu này.", [document.id])

        self.assertIn("1. Summary of academic procedures [1]", accepted.assistant_message.content)
        self.assertEqual([item["document_id"] for item in accepted.assistant_message.citations],
                         [document.id])
        self.service.answer_generator = lambda question, context: (
            "1. The document contains 99 procedures [1]"
        )
        rejected = self.service.ask(self.user.id, "Tóm tắt tài liệu này.", [document.id])
        self.assertEqual(rejected.assistant_message.content, GENERATION_FAILURE_MESSAGE)
        self.assertEqual(rejected.assistant_message.citations, [])

    def test_summary_uses_excerpt_citations_not_document_section_numbers(self):
        document = self._indexed_document("computer-networks-synthetic.txt", b"summary")
        self.storage.repository.mark_indexed(document.id, self.user.id, 2)
        document = self.storage.get_document(document.id, self.user.id)
        source_sections = (
            "## 1. TCP and UDP\nTCP provides reliable ordered delivery. UDP is connectionless.",
            "## 3. Network Performance\nDelay = packet size / transmission rate. 12000 bits at 2000000 bps is 0.006 seconds.",
        )
        hits = [self._hit(document, text) for text in source_sections]
        hits[0]["section"] = "TCP and UDP"
        hits[1]["section"] = "Network Performance"
        for index, hit in enumerate(hits):
            hit["chunk_id"] = f"{document.id}:c{index}"
        FakeVectorStore.document_hits = [
            {key: value for key, value in hit.items() if key != "score"}
            for hit in hits
        ]
        unsupported = (
            "TCP provides reliable ordered delivery [1]. UDP is connectionless [1]. "
            "Network delay is 0.006 seconds [3]."
        )
        prompts = []

        def generate_summary(question, context):
            prompts.append(question)
            self.assertEqual([item.citation_id for item in context.citations], [1, 2])
            return unsupported

        self.service.answer_generator = generate_summary
        rejected = self.service.ask(
            self.user.id, "Tóm tắt toàn bộ tài liệu này.", [document.id]
        )
        self.assertEqual(rejected.assistant_message.content, GENERATION_FAILURE_MESSAGE)
        self.assertEqual(rejected.assistant_message.citations, [])
        self.assertIn("Số trong tiêu đề/mục tài liệu không phải citation ID", prompts[0])
        self.assertIn("Citation ID hợp lệ duy nhất trong request này: [1], [2]", prompts[0])
        self.assertIn("không dùng citation đầu bullet để bao phủ các câu sau", prompts[0])
        self.assertIn("[1] -> TCP and UDP", prompts[0])
        self.assertIn("[2] -> Network Performance", prompts[0])

        corrected = unsupported.replace("[3]", "[2]")
        self.service.answer_generator = lambda question, context: corrected
        accepted = self.service.ask(
            self.user.id, "Tóm tắt toàn bộ tài liệu này.", [document.id]
        )
        self.assertIn("0.006 seconds [2]", accepted.assistant_message.content)
        self.assertEqual(
            [item["citation_id"] for item in accepted.assistant_message.citations],
            [1, 2],
        )

    def test_chat_accepts_calculation_citation_after_sentence_punctuation(self):
        tuition = self._indexed_document("tuition.txt", b"tuition")
        scholarship = self._indexed_document("scholarship.txt", b"scholarship")
        FakeVectorStore.hits = [
            self._hit(tuition, "Honors tuition is 58,000,000 VND."),
            self._hit(scholarship, "Beacon Scholarship covers 50% of tuition."),
        ]
        FakeVectorStore.hits[1]["score"] = 0.98
        self.service.answer_generator = lambda question, context: (
            "Honors tuition after the 50% Beacon scholarship is "
            "58,000,000 - (58,000,000 * 50%) = 29,000,000 VND. [1][2]"
        )

        accepted = self.service.ask(
            self.user.id, "Honors tuition after Beacon scholarship?",
            [tuition.id, scholarship.id],
        )

        self.assertIn("29,000,000 VND", accepted.assistant_message.content)
        self.assertEqual(
            {item["document_id"] for item in accepted.assistant_message.citations},
            {tuition.id, scholarship.id},
        )

    def test_chat_summary_accepts_grounded_calculation_citations_after_punctuation(self):
        tuition = self._indexed_document("tuition.txt", b"tuition")
        scholarship = self._indexed_document("scholarship.txt", b"scholarship")
        FakeVectorStore.document_hits = [
            {key: value for key, value in self._hit(
                tuition, "Honors tuition is 58,000,000 VND."
            ).items() if key != "score"},
            {key: value for key, value in self._hit(
                scholarship, "Beacon Scholarship covers 50% of tuition."
            ).items() if key != "score"},
        ]
        self.service.answer_generator = lambda question, context: (
            "Honors tuition is 58,000,000 VND and Beacon covers 50%. "
            "Remaining tuition: 58,000,000 - (58,000,000 * 50%) = "
            "29,000,000 VND. [1][2]"
        )

        result = self.service.ask(
            self.user.id, "Tóm tắt học phí và học bổng",
            [tuition.id, scholarship.id],
        )

        self.assertIn("29,000,000 VND", result.assistant_message.content)
        self.assertEqual(
            {item["document_id"] for item in result.assistant_message.citations},
            {tuition.id, scholarship.id},
        )

    def test_chat_still_rejects_wrong_result_and_fabricated_exception(self):
        document = self._indexed_document("tuition.txt", b"tuition")
        FakeVectorStore.hits = [self._hit(
            document, "Honors tuition is 58,000,000 VND with a 50% scholarship."
        )]
        answers = (
            "58,000,000 * 50% = 30,000,000 VND. [1]",
            "Honors tuition except Beacon is 29,000,000 VND. [1]",
        )
        for answer in answers:
            with self.subTest(answer=answer):
                self.service.answer_generator = lambda question, context, answer=answer: answer
                rejected = self.service.ask(
                    self.user.id, "Tính học phí Honors sau học bổng",
                    [document.id],
                )
                self.assertEqual(rejected.assistant_message.content, GENERATION_FAILURE_MESSAGE)
                self.assertEqual(rejected.assistant_message.citations, [])

    def test_grounded_exponent_answer_accepts_only_correct_result(self):
        document = self._indexed_document("subnet-guide.txt", b"subnet formula")
        FakeVectorStore.hits = [self._hit(
            document,
            "Subnet formula is 2^(new prefix length - old prefix length), with /24 and /27 giving inputs 27 and 24.",
        )]
        self.service.answer_generator = lambda question, context: "Subnet count: 2^(27 - 24) = 8 [1]"
        accepted = self.service.ask(
            self.user.id, "How many subnets from /24 to /27?", [document.id]
        )
        self.assertIn("= 8 [1]", accepted.assistant_message.content)

        self.service.answer_generator = lambda question, context: "Subnet count: 2^(27 - 24) = 9 [1]"
        rejected = self.service.ask(
            self.user.id, "How many subnets from /24 to /27?", [document.id]
        )
        self.assertEqual(rejected.assistant_message.content, GENERATION_FAILURE_MESSAGE)

    def test_equivalent_subnet_answer_formats_remain_valid(self):
        document = self._indexed_document("subnet-formats.txt", b"subnet formats")
        FakeVectorStore.hits = [self._hit(
            document,
            "Subnet count is 2^(27 - 24) = 8 for the /24 to /27 example.",
        )]
        answers = (
            "Subnet count: 2^(27 - 24) = 8 [1]",
            r"Subnet count: $2^{(27 - 24)} = 8$ [1]",
            "There are 8 subnets when dividing /24 into /27 networks [1]",
        )
        for answer in answers:
            with self.subTest(answer=answer):
                calls = []
                self.service.answer_generator = lambda question, context: (
                    calls.append(question) or answer
                )
                result = self.service.ask(
                    self.user.id, "How many subnets from /24 to /27?", [document.id]
                )
                self.assertNotEqual(
                    result.assistant_message.content, GENERATION_FAILURE_MESSAGE
                )
                self.assertEqual(len(calls), 1)

    def test_hierarchical_summary_preserves_remapped_citations_and_rejects_claim(self):
        chunk_count = int(self.config["retrieval"]["top_k"]) + 1
        document = self._indexed_document("long-summary.txt", b"long")
        self.storage.repository.mark_indexed(document.id, self.user.id, chunk_count)
        document = self.storage.get_document(document.id, self.user.id)
        hits = [self._hit(document, "Academic procedure details.") for _ in range(chunk_count)]
        for index, hit in enumerate(hits):
            hit["chunk_id"] = f"{document.id}:c{index}"
        FakeVectorStore.document_hits = [
            {key: value for key, value in hit.items() if key != "score"}
            for hit in hits
        ]
        calls = []

        def summarize(question, context):
            calls.append(context)
            citations = " ".join(f"[{item.citation_id}]" for item in context.citations)
            return f"1. Summary of academic procedures {citations}"

        self.service.answer_generator = summarize
        accepted = self.service.ask(self.user.id, "Tóm tắt tài liệu này.", [document.id])

        self.assertGreater(len(calls), 1)
        self.assertEqual(
            {item["chunk_id"] for item in accepted.assistant_message.citations},
            {hit["chunk_id"] for hit in hits},
        )
        self.service.answer_generator = lambda question, context: (
            "1. Summary says there are 99 procedures [1]"
            if question.startswith("Combine these ordered group summaries")
            else "1. Summary of academic procedures [1]"
        )
        rejected = self.service.ask(self.user.id, "Tóm tắt tài liệu này.", [document.id])
        self.assertEqual(rejected.assistant_message.content, GENERATION_FAILURE_MESSAGE)
        self.assertEqual(rejected.assistant_message.citations, [])

    def test_hierarchical_summary_logs_safe_unknown_error_reason(self):
        document = self._large_summary_document(int(self.config["retrieval"]["top_k"]) + 1)

        def fail_summary(question, context):
            raise RuntimeError("private provider or response detail")

        self.service.answer_generator = fail_summary
        with patch("src.chat.service.logger") as logger:
            result = self.service.ask(
                self.user.id, "Tóm tắt tài liệu này.", [document.id]
            )

        self.assertEqual(result.assistant_message.content, GENERATION_FAILURE_MESSAGE)
        self.assertEqual(
            logger.error.call_args.args,
            ("chat_generation_failed route=document_summary reason=%s error_type=%s",
             "unknown_error", "RuntimeError"),
        )

    def test_summary_call_limit_returns_cited_partial_coverage(self):
        document = self._large_summary_document(17)
        self.config["prompts"]["summary_max_gemini_calls"] = 2
        contexts = []

        def summarize(question, context):
            contexts.append(context)
            return "Section summary [1]"

        self.service.answer_generator = summarize
        result = self.service.ask(self.user.id, "Tóm tắt tài liệu", [document.id])

        self.assertEqual(len(contexts), 2)
        self.assertTrue(all(len(context.text) <= self.config["prompts"]["summary_max_context_chars"]
                            for context in contexts))
        self.assertIn("đã xử lý 10/17 đoạn", result.assistant_message.content)
        self.assertIn("bỏ qua 7", result.assistant_message.content)
        self.assertIn("giới hạn tài nguyên", result.assistant_message.content)
        self.assertTrue(result.assistant_message.citations)

    def test_summary_call_limit_covers_group_merge_and_final_calls(self):
        document = self._large_summary_document(6)
        self.config["prompts"]["summary_max_gemini_calls"] = 3
        contexts = []
        self.service.answer_generator = lambda question, context: contexts.append(context) or "Section summary [1]"

        result = self.service.ask(self.user.id, "Tóm tắt tài liệu", [document.id])

        self.assertEqual(len(contexts), 3)
        self.assertIn("đã xử lý 6/6 đoạn", result.assistant_message.content)
        self.assertIn("bỏ qua 0", result.assistant_message.content)
        self.assertIn("giới hạn tài nguyên", result.assistant_message.content)
        self.assertTrue(result.assistant_message.citations)

    def test_summary_time_limit_returns_completed_groups(self):
        document = self._large_summary_document(12)
        self.config["prompts"]["summary_max_processing_seconds"] = 5
        now = {"value": 0}
        calls = []

        def advance_time(question, context):
            calls.append(context)
            now["value"] = 6
            return "Section summary [1]"

        self.service.answer_generator = advance_time
        with patch("src.chat.summary_budget.monotonic", side_effect=lambda: now["value"]):
            result = self.service.ask(self.user.id, "Tóm tắt tài liệu", [document.id])

        self.assertEqual(len(calls), 1)
        self.assertIn("đã xử lý 5/12 đoạn", result.assistant_message.content)
        self.assertIn("bỏ qua 7", result.assistant_message.content)
        self.assertIn("giới hạn tài nguyên", result.assistant_message.content)
        self.assertTrue(result.assistant_message.citations)

    def test_oversized_summary_context_is_omitted_without_truncation(self):
        document = self._large_summary_document(6)
        self.config["prompts"]["summary_max_context_chars"] = 8
        self.service.answer_generator = lambda question, context: self.fail("Oversized context reached generation")

        result = self.service.ask(self.user.id, "Tóm tắt tài liệu", [document.id])

        self.assertIn(FALLBACK_MESSAGE, result.assistant_message.content)
        self.assertIn("đã xử lý 0/6 đoạn", result.assistant_message.content)
        self.assertIn("bỏ qua 6", result.assistant_message.content)
        self.assertIn("giới hạn tài nguyên", result.assistant_message.content)
        self.assertEqual(result.assistant_message.citations, [])

    def test_percentage_discount_and_remaining_amounts_at_all_rates(self):
        fees = self._indexed_document("fees.txt", b"tuition")
        award = self._indexed_document("award.txt", b"scholarship")
        rates = (10, 25, 50, 75, 100)
        for rate in rates:
            with self.subTest(rate=rate):
                FakeVectorStore.hits = [
                    self._hit(fees, "Honors tuition per semester: 58,000,000 VND"),
                    self._hit(award, f"Scholarship covers {rate}% of tuition. "
                                      "The scholarship percentage applies to the tuition of the student's own program."),
                ]
                discount = 58_000_000 * rate // 100
                remaining = 58_000_000 - discount
                answers = (
                    f"Discount amount: 58,000,000 * {rate}% = {discount:,} VND [1][2]",
                    f"Remaining tuition: 58,000,000 - (58,000,000 * {rate}%) = {remaining:,} VND [1][2]",
                )
                for answer in answers:
                    self.service.answer_generator = lambda question, context, answer=answer: answer
                    result = self.service.ask(self.user.id, "Calculate scholarship and remaining tuition",
                                              [fees.id, award.id])
                    self.assertIn("VND [1][2]", result.assistant_message.content)
                    self.assertEqual({item["document_id"] for item in result.assistant_message.citations},
                                     {fees.id, award.id})
                incorrect = answers[0].replace(f"{discount:,}", f"{discount + 1:,}")
                self.service.answer_generator = lambda question, context: incorrect
                rejected = self.service.ask(self.user.id, "Calculate scholarship amount",
                                            [fees.id, award.id])
                self.assertEqual(rejected.assistant_message.content, GENERATION_FAILURE_MESSAGE)

    def test_follow_up_uses_only_current_context_citation_mapping(self):
        document = self._indexed_document("network.txt", b"network")
        target = self._hit(document, "Document reference code: NET-RAG-103-2026")
        other = self._hit(document, "Network revision: 2026")
        target["chunk_id"] = f"{document.id}:c0"
        other["chunk_id"] = f"{document.id}:c1"
        FakeVectorStore.hits = [target, other]
        self.service.answer_generator = lambda question, context: "Reference code is NET-RAG-103-2026 [1]"
        first = self.service.ask(self.user.id, "Document reference code?", [document.id])
        FakeVectorStore.hits = [other, target]

        def answer_from_current_context(question, context):
            citation_id = next(item.citation_id for item in context.citations
                               if item.metadata["chunk_id"] == target["chunk_id"])
            self.assertNotIn("[1]", question)
            return f"NET-RAG-103-2026 [{citation_id}]"

        self.service.answer_generator = answer_from_current_context
        follow_up = self.service.ask(self.user.id, "And what is its reference code?",
                                     [document.id], first.conversation.id)
        self.assertEqual(follow_up.assistant_message.citations[0]["chunk_id"], target["chunk_id"])

    def test_network_prefix_calculation_is_validated_in_chat_pipeline(self):
        document = self._indexed_document("prefixes.txt", b"prefixes")
        FakeVectorStore.hits = [self._hit(
            document,
            "The number of subnets is determined by the formula 2^(27-24).",
        )]
        query = "Chia /24 thành /27 được bao nhiêu mạng con?"
        self.service.answer_generator = lambda question, context: "2^(27-24) = 8 [1]"

        accepted = self.service.ask(self.user.id, query, [document.id])

        self.assertIn("= 8 [1]", accepted.assistant_message.content)
        self.assertEqual(accepted.assistant_message.citations[0]["document_id"], document.id)

    def test_provider_citation_error_repairs_supported_subnet_answer_once(self):
        document = self._indexed_document("prefixes.txt", b"prefixes")
        FakeVectorStore.hits = [self._hit(
            document,
            "The number of subnets is determined by the formula 2^(27-24) = 8.",
        )]
        calls = []
        model_responses = iter((
            "The subnet count is 8 [99]",
            "The subnet count is 8 [1]",
        ))

        def generate(question, context):
            calls.append(question)
            client = Mock()
            client.models.generate_content.return_value = SimpleNamespace(
                text=next(model_responses)
            )
            return generate_grounded_answer(
                question, context, "synthetic-model", api_key="test-key", client=client
            )

        self.service.answer_generator = generate
        result = self.service.ask(
            self.user.id, "Chia /24 thành /27 được bao nhiêu mạng con?", [document.id]
        )

        self.assertIn("The subnet count is 8 [1]", result.assistant_message.content)
        self.assertEqual(len(calls), 2)
        self.assertIn("ÁNH XẠ CITATION HIỆN TẠI BEGIN", calls[1])
        self.assertEqual(result.assistant_message.citations[0]["document_id"], document.id)

    def test_provider_missing_citation_repairs_supported_subnet_answer_once(self):
        document = self._indexed_document("prefixes.txt", b"missing citation")
        FakeVectorStore.hits = [self._hit(
            document,
            "The number of subnets is determined by the formula 2^(27-24) = 8.",
        )]
        calls = []
        model_responses = iter((
            "The subnet count is 8",
            "The subnet count is 8 [1]",
        ))

        def generate(question, context):
            calls.append(question)
            client = Mock()
            client.models.generate_content.return_value = SimpleNamespace(
                text=next(model_responses)
            )
            return generate_grounded_answer(
                question, context, "synthetic-model", api_key="test-key", client=client
            )

        self.service.answer_generator = generate
        result = self.service.ask(
            self.user.id, "Chia /24 thành /27 được bao nhiêu mạng con?", [document.id]
        )

        self.assertIn("The subnet count is 8 [1]", result.assistant_message.content)
        self.assertEqual(len(calls), 2)

    def test_provider_citation_error_does_not_repair_unsupported_calculation(self):
        document = self._indexed_document("prefixes.txt", b"prefixes")
        FakeVectorStore.hits = [self._hit(
            document,
            "The number of subnets is determined by the formula 2^(27-24) = 8.",
        )]
        calls = []

        def generate(question, context):
            calls.append(question)
            error = RuntimeError("sanitized provider validation failure")
            error.diagnostic_reason = "out_of_context_citations"
            error.failed_answer = "The subnet count is 9 [99]"
            raise error

        self.service.answer_generator = generate
        result = self.service.ask(
            self.user.id, "Chia /24 thành /27 được bao nhiêu mạng con?", [document.id]
        )

        self.assertEqual(result.assistant_message.content, GENERATION_FAILURE_MESSAGE)
        self.assertEqual(len(calls), 1)
        self.assertEqual(result.assistant_message.citations, [])

    def test_provider_citation_repair_rejects_changed_claims_and_invalid_ids(self):
        cases = (
            ("The subnet count is 9 [1]", "content_changed"),
            ("The subnet count is 8 [99]", "invalid_citation"),
        )
        for corrected, case_name in cases:
            with self.subTest(case=case_name):
                document = self._indexed_document("prefixes.txt", case_name.encode())
                FakeVectorStore.hits = [self._hit(
                    document,
                    "The number of subnets is determined by the formula 2^(27-24) = 8.",
                )]
                calls = []

                def generate(question, context):
                    calls.append(question)
                    if len(calls) == 1:
                        error = RuntimeError("sanitized provider validation failure")
                        error.diagnostic_reason = "out_of_context_citations"
                        error.failed_answer = "The subnet count is 8 [99]"
                        raise error
                    return corrected

                self.service.answer_generator = generate
                result = self.service.ask(
                    self.user.id,
                    "Chia /24 thành /27 được bao nhiêu mạng con?",
                    [document.id],
                )

                self.assertEqual(result.assistant_message.content, GENERATION_FAILURE_MESSAGE)
                self.assertEqual(result.assistant_message.citations, [])
                self.assertEqual(len(calls), 2)

    def test_early_citation_repair_is_bounded_and_validates_summary_claims(self):
        document = self._two_source_summary_document()
        failed = (
            "There are 8 subnets [99]. Delay is 0.006 seconds [99]. "
            "Document reference code is NET-RAG-103-2026 [99]."
        )
        corrected = failed.replace("[99]", "[1]", 1).replace("[99]", "[2]")
        calls = []

        def generate(question, context):
            calls.append(question)
            if len(calls) == 1:
                error = RuntimeError("sanitized provider validation failure")
                error.diagnostic_reason = "out_of_context_citations"
                error.failed_answer = failed
                raise error
            return corrected

        self.service.answer_generator = generate
        result = self.service.ask(
            self.user.id, "Tóm tắt toàn bộ tài liệu này.", [document.id]
        )

        self.assertIn("There are 8 subnets [1]", result.assistant_message.content)
        self.assertIn("Delay is 0.006 seconds [2]", result.assistant_message.content)
        self.assertIn("NET-RAG-103-2026 [2]", result.assistant_message.content)
        self.assertEqual(len(calls), 2)
        self.assertIn("ÁNH XẠ CITATION HIỆN TẠI BEGIN", calls[1])

    def test_chat_pipeline_rejects_wrong_and_unrelated_derived_results(self):
        document = self._indexed_document("facts.txt", b"facts")
        query = "Chia /24 thành /27 được bao nhiêu mạng con?"
        cases = (
            ("The number of subnets is determined by the formula 2^(27-24).",
             "2^(27-24) = 9 [1]"),
            ("Prefixes 24 and 27 appear in unrelated examples; course has 8 sections.",
             "2^(27-24) = 8 [1]"),
        )
        for evidence, answer in cases:
            with self.subTest(evidence=evidence):
                FakeVectorStore.hits = [self._hit(document, evidence)]
                self.service.answer_generator = lambda question, context, answer=answer: answer
                result = self.service.ask(self.user.id, query, [document.id])
                self.assertEqual(result.assistant_message.content, GENERATION_FAILURE_MESSAGE)
                self.assertEqual(result.assistant_message.citations, [])

    def test_chat_pipeline_validates_unit_conversion_result_and_citation(self):
        document = self._indexed_document("measurements.txt", b"measurements")
        FakeVectorStore.hits = [self._hit(
            document,
            "The reference defines 1 km = 1000 m. The route measures 2 km.",
        )]
        self.service.answer_generator = lambda question, context: "2 km to m = 2000 m [1]"

        accepted = self.service.ask(self.user.id, "Convert the sourced distance", [document.id])

        self.assertIn("2000 m [1]", accepted.assistant_message.content)
        self.assertEqual(accepted.assistant_message.citations[0]["document_id"], document.id)
        self.service.answer_generator = lambda question, context: "2 km to m = 2001 m [1]"
        rejected = self.service.ask(self.user.id, "Convert the sourced distance", [document.id])
        self.assertEqual(rejected.assistant_message.content, GENERATION_FAILURE_MESSAGE)
        self.assertEqual(rejected.assistant_message.citations, [])

    def test_hierarchical_summary_bounds_calls_and_excludes_foreign_hits(self):
        document = self._indexed_document("long.txt", b"long")
        self.storage.repository.mark_indexed(document.id, self.user.id, 7)
        document = self.storage.get_document(document.id, self.user.id)
        own_hits = [self._hit(document, f"Section_{index} evidence") for index in range(6)]
        for index, hit in enumerate(own_hits):
            hit["chunk_id"] = f"{document.id}:c{index}"
        foreign = {**own_hits[0], "user_id": self.other.id, "text": "PRIVATE_FOREIGN_EVIDENCE"}
        FakeVectorStore.document_hits = [foreign, *own_hits]
        contexts = []

        def summarize(question, context):
            contexts.append(context)
            self.assertNotIn("PRIVATE_FOREIGN_EVIDENCE", context.text)
            return "Supported summary [1]"

        self.service.answer_generator = summarize
        started = perf_counter()
        result = self.service.ask(self.user.id, "Tóm tắt tài liệu", [document.id])
        elapsed = perf_counter() - started
        budget = self.config["prompts"]["context_token_budget"]
        self.assertEqual(len(contexts), 4)
        self.assertTrue(all(context.token_count <= budget for context in contexts))
        self.assertIn("đã xử lý 6/7 đoạn", result.assistant_message.content)
        self.assertIn("bỏ qua 1", result.assistant_message.content)
        self.assertGreaterEqual(elapsed, 0)

    def test_provider_citation_failure_remains_generation_failure(self):
        document = self._indexed_document("network.txt", b"reference")
        FakeVectorStore.hits = [self._hit(document, "Document reference code: NET-RAG-103-2026")]

        def invalid_provider(question, context):
            raise RuntimeError("Provider validation failed") from OutOfContextCitationError("private response")

        self.service.answer_generator = invalid_provider
        with patch("src.chat.service.logger") as logger:
            result = self.service.ask(self.user.id, "Document reference code là gì?", [document.id])
        self.assertEqual(result.assistant_message.content, GENERATION_FAILURE_MESSAGE)
        self.assertEqual(logger.error.call_args.args[1], "out_of_context_citations")

    def test_advisory_claim_mode_preserves_answer_compatibility(self):
        document = self._indexed_document("guide.txt", b"guide")
        FakeVectorStore.hits = [self._hit(document, "This document describes the enrollment steps.")]
        answer = "Fact: Program summarizes enrollment steps [1]"
        self.service.answer_generator = lambda question, context: answer

        self.config["llm"]["claim_validation_mode"] = "advisory"
        accepted = self.service.ask(self.user.id, "What does it explain?", [document.id])
        self.assertTrue(accepted.assistant_message.content.startswith(answer))

        self.config["llm"]["claim_validation_mode"] = "strict"
        rejected = self.service.ask(self.user.id, "What does it explain?", [document.id])
        self.assertEqual(rejected.assistant_message.content, GENERATION_FAILURE_MESSAGE)

        self.config["llm"]["claim_validation_mode"] = "advisory"
        self.service.answer_generator = lambda question, context: (
            "Fact: Program summarizes enrollment steps except international applicants [1]"
        )
        fabricated = self.service.ask(self.user.id, "What does it explain?", [document.id])
        self.assertEqual(fabricated.assistant_message.content, GENERATION_FAILURE_MESSAGE)

        self.service.answer_generator = lambda question, context: "Fact: Program summarizes steps [99]"
        invalid_citation = self.service.ask(self.user.id, "What does it explain?", [document.id])
        self.assertEqual(invalid_citation.assistant_message.content, GENERATION_FAILURE_MESSAGE)

    def test_short_fact_and_strict_citations_through_chat(self):
        document = self._indexed_document("network.txt", b"reference code")
        FakeVectorStore.hits = [self._hit(document, "Document reference code: NET-RAG-103-2026")]
        self.service.answer_generator = lambda question, context: "NET-RAG-103-2026 [1]"
        valid = self.service.ask(self.user.id, "Document reference code là gì?", [document.id])
        self.assertTrue(valid.assistant_message.content.startswith("NET-RAG-103-2026 [1]"))
        self.assertEqual(valid.assistant_message.citations[0]["document_id"], document.id)
        for answer in ("NET-RAG-103-2027 [1]", "NET-RAG-103-2026 [99]", "NET-RAG-103-2026"):
            with self.subTest(answer=answer):
                self.service.answer_generator = lambda question, context: answer
                rejected = self.service.ask(self.user.id, "Document reference code là gì?", [document.id])
                self.assertEqual(rejected.assistant_message.content, GENERATION_FAILURE_MESSAGE)

    def test_grounded_percentage_result_and_partial_evidence_through_chat(self):
        fees = self._indexed_document("fees.txt", b"tuition")
        scholarship = self._indexed_document("aid.txt", b"scholarship")
        FakeVectorStore.hits = [
            self._hit(fees, "Tuition per semester: Honors Program 58,000,000 VND"),
            self._hit(scholarship, "Beacon Scholarship covers 50% of tuition"),
        ]
        self.service.answer_generator = lambda question, context: (
            "Honors tuition: 58,000,000 * 50% = 29,000,000 VND [1][2]"
        )
        valid = self.service.ask(self.user.id, "Honors tuition after Beacon?", [fees.id, scholarship.id])
        self.assertIn("29,000,000 VND", valid.assistant_message.content)
        self.assertEqual({item["document_id"] for item in valid.assistant_message.citations},
                         {fees.id, scholarship.id})
        self.service.answer_generator = lambda question, context: (
            "Honors tuition: 58,000,000 * 50% = 29,000,000 VND [1][2]. Phần khác chưa có nguồn."
        )
        partial = self.service.ask(self.user.id, "Honors tuition after Beacon and dormitory price?",
                                   [fees.id, scholarship.id])
        self.assertIn("chưa có nguồn", partial.assistant_message.content)
        for answer in ("58,000,000 * 50% = 30,000,000 VND [1][2]",
                       "58,000,000 * 50% = 29,000,000 VND [1]",
                       "Honors tuition except Beacon: 29,000,000 VND [1][2]"):
            with self.subTest(answer=answer):
                self.service.answer_generator = lambda question, context: answer
                rejected = self.service.ask(self.user.id, "Honors tuition after Beacon?",
                                            [fees.id, scholarship.id])
                self.assertEqual(rejected.assistant_message.content, GENERATION_FAILURE_MESSAGE)
        FakeVectorStore.hits = [self._hit(fees, "100 applicants enrolled"),
                                self._hit(scholarship, "20% discount for students")]
        self.service.answer_generator = lambda question, context: "100 * 20% = 20 [1][2]"
        unrelated = self.service.ask(self.user.id, "What is the discount?", [fees.id, scholarship.id])
        self.assertEqual(unrelated.assistant_message.content, GENERATION_FAILURE_MESSAGE)
        FakeVectorStore.hits = []
        self.service.answer_generator = lambda question, context: self.fail("Generation must not run")
        absent = self.service.ask(self.user.id, "Unknown?", [fees.id])
        self.assertEqual(absent.assistant_message.content, FALLBACK_MESSAGE)

    def test_unselected_hits_never_reach_generation_or_summary(self):
        selected = self._indexed_document("selected.txt", b"selected")
        other = self._indexed_document("other.txt", b"other")
        foreign = self._hit(other, "PRIVATE_2026")
        owned = self._hit(selected, "PUBLIC_2026")
        FakeVectorStore.hits = [foreign, owned]
        answer = self.service.ask(self.user.id, "What code?", [selected.id])
        self.assertNotIn("PRIVATE_2026", self.generated_contexts[-1].text)
        self.assertEqual(answer.assistant_message.citations[0]["document_id"], selected.id)
        FakeVectorStore.document_hits = [foreign, {**owned, "user_id": self.other.id}, owned]
        self.generated_contexts.clear()
        self.service.ask(self.user.id, "Tóm tắt tài liệu", [selected.id])
        self.assertTrue(all("PRIVATE_2026" not in context.text for context in self.generated_contexts))

    def test_long_summary_processes_chunks_beyond_old_cap(self):
        document = self._indexed_document("very-long.txt", b"long")
        self.config["prompts"]["summary_max_gemini_calls"] = 64
        self.storage.repository.mark_indexed(document.id, self.user.id, 161)
        hits = [self._hit(document, f"Section_{index}") for index in range(161)]
        for index, hit in enumerate(hits):
            hit["chunk_id"] = f"{document.id}:c{index}"
        FakeVectorStore.document_hits = hits
        seen = []
        def summarize(question, context):
            seen.extend(item.metadata["chunk_id"] for item in context.citations)
            return "Source [1]"
        self.service.answer_generator = summarize
        result = self.service.ask(self.user.id, "Tóm tắt toàn bộ tài liệu", [document.id])
        self.assertIn(f"{document.id}:c160", seen)
        self.assertIn("đã xử lý 161/161", result.assistant_message.content)
        self.assertIn("bỏ qua 0", result.assistant_message.content)
        self.assertIn("1 đoạn được dẫn nguồn", result.assistant_message.content)

    def test_summary_budget_omission_is_explicit_not_generation_failure(self):
        document = self._indexed_document("oversized.txt", b"oversized")
        self.config["prompts"]["context_token_budget"] = 2
        FakeVectorStore.document_hits = [self._hit(document, "one two three four")]
        result = self.service.ask(self.user.id, "Tóm tắt tài liệu", [document.id])
        self.assertIn(FALLBACK_MESSAGE, result.assistant_message.content)
        self.assertIn("bỏ qua 1", result.assistant_message.content)
        self.assertNotEqual(result.assistant_message.content, GENERATION_FAILURE_MESSAGE)

    def test_mocked_partial_and_conflicting_answer_retains_both_sources(self):
        first = self._indexed_document("old.txt", b"old")
        second = self._indexed_document("amended.txt", b"amended")
        FakeVectorStore.hits = [self._hit(first, "Quy định cũ: 20 credits"),
                                self._hit(second, "Sửa đổi: 25 credits")]
        FakeVectorStore.hits[1]["chunk_id"] = f"{second.id}:c1"
        self.service.answer_generator = lambda question, context: "Quy định cũ 20 [1]; sửa đổi 25 [2]. Phần còn lại chưa có nguồn."
        result = self.service.ask(self.user.id, "Quy định cũ? Sửa đổi? Ngoại lệ?", [first.id, second.id])
        self.assertEqual({item["document_id"] for item in result.assistant_message.citations}, {first.id, second.id})
        self.assertIn("chưa có nguồn", result.assistant_message.content)

    def test_long_summary_reports_incomplete_indexed_coverage(self):
        document = self._indexed_document("long.txt", b"long")
        self.storage.repository.mark_indexed(document.id, self.user.id, 50)
        document = self.storage.get_document(document.id, self.user.id)
        hits = [self._hit(document, f"Section {index}") for index in range(41)]
        for index, hit in enumerate(hits):
            hit["chunk_id"] = f"{document.id}:c{index}"
            hit["chunk_index"] = index
        FakeVectorStore.document_hits = [{key: value for key, value in hit.items() if key != "score"} for hit in hits]
        result = self.service.ask(self.user.id, "Tóm tắt toàn bộ tài liệu", [document.id])
        self.assertEqual(result.assistant_message.retrieved_chunk_count, 41)
        self.assertIn("/50 đoạn", result.assistant_message.content)

    def test_document_calculation_uses_scoped_evidence_not_ungrounded_path(self):
        document = self._indexed_document("values.txt", b"values")
        FakeVectorStore.hits = [self._hit(document, "1,5 units with 25% discount")]
        result = self.service.ask(self.user.id, "Tính 1,5 * 25%", [document.id])
        self.assertIn("0.375 [1]", result.assistant_message.content)
        self.assertEqual(result.assistant_message.citations[0]["document_id"], document.id)
        missing = self.service.ask(self.user.id, "Tính 1,5 * 90%", [document.id])
        self.assertEqual(missing.assistant_message.content, FALLBACK_MESSAGE)
        with self.assertRaises(LookupError):
            self.service.ask(self.other.id, "Tính 1,5 * 25%", [document.id])

    def test_document_switch_cannot_reuse_old_citations(self):
        first = self._indexed_document("first.txt", b"first")
        second = self._indexed_document("second.txt", b"second")
        FakeVectorStore.hits = [self._hit(first, "50% of 50%"), self._hit(second, "30% of 30%")]
        initial = self.service.ask(self.user.id, "Tính 50% * 50%", [first.id])
        switched = self.service.ask(self.user.id, "Tính 50% * 50%", [second.id], initial.conversation.id)
        self.assertEqual(switched.assistant_message.content, FALLBACK_MESSAGE)
        self.assertEqual(switched.assistant_message.citations, [])


if __name__ == "__main__":
    unittest.main()
