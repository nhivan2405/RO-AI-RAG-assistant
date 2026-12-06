import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from src.chat.service import _question_with_history
from src.llm.gemini import (GeminiUnavailableError, OutOfContextCitationError,
                            generate_grounded_answer, generation_failure_reason)
from src.prompts.context_builder import build_context, remove_citation_markers
from src.retrieval.retriever import FALLBACK_MESSAGE


class GeminiDiagnosticsTest(unittest.TestCase):
    def setUp(self):
        self.context = build_context([{"chunk_id": "c1", "text": "Private evidence", "score": 0.9}], 100)

    def _run_failure(self, response=None, error=None):
        client = Mock()
        client.models.generate_content.side_effect = error
        if error is None:
            client.models.generate_content.return_value = response
        with patch("src.llm.gemini.logger") as logger:
            with self.assertRaises(RuntimeError) as raised:
                generate_grounded_answer("Private question", self.context, "test-model",
                                         api_key="private-key", client=client)
        format_string, *values = logger.error.call_args.args
        self.assertEqual(format_string,
                         "gemini_request_failed model=%s error_type=%s reason=%s provider_status=%s")
        self.assertNotIn("Private", str(values))
        self.assertNotIn("private-key", str(values))
        return raised.exception, values, client

    def test_empty_response(self):
        raised, values, client = self._run_failure(SimpleNamespace(text="  "))
        self.assertEqual(values[2:], ["empty_response", "unavailable"])
        self.assertIs(type(raised), RuntimeError)
        client.models.generate_content.assert_called_once()

    def test_invalid_citations(self):
        raised, values, client = self._run_failure(SimpleNamespace(text="Unsupported [2]"))
        self.assertEqual(values[2:], ["out_of_context_citations", "unavailable"])
        self.assertIs(type(raised), RuntimeError)
        client.models.generate_content.assert_called_once()

    def test_short_factual_answer_without_citation(self):
        raised, values, client = self._run_failure(SimpleNamespace(text="NET-RAG-103-2026"))
        self.assertEqual(values[2:], ["missing_citations", "unavailable"])
        self.assertIs(type(raised), RuntimeError)
        client.models.generate_content.assert_called_once()

    def test_short_factual_answer_with_current_citation(self):
        client = Mock()
        client.models.generate_content.return_value = SimpleNamespace(text="NET-RAG-103-2026 [1]")
        answer = generate_grounded_answer("Reference code?", self.context, "test-model",
                                          api_key="private-key", client=client)
        self.assertEqual(answer, "NET-RAG-103-2026 [1]")
        prompt = client.models.generate_content.call_args.kwargs["contents"]
        self.assertIn("EVIDENCE hiện tại", prompt)
        self.assertIn("câu trả lời ngắn", prompt)
        self.assertIn("Chỉ dùng các ID citation hiện tại: [1]", prompt)
        self.assertIn("viết rõ biểu thức", prompt)
        self.assertIn("Được phép diễn giải lại", prompt)
        self.assertIn("kết quả được phép không xuất hiện nguyên văn", prompt)
        self.assertIn("[1] [2]", prompt)
        config = client.models.generate_content.call_args.kwargs["config"]
        self.assertEqual(config.temperature, 0.0)

    def test_wrapped_provider_and_validation_reasons_are_safe(self):
        try:
            raise RuntimeError("private response") from OutOfContextCitationError("private content")
        except RuntimeError as error:
            self.assertEqual(generation_failure_reason(error), "out_of_context_citations")
        try:
            raise RuntimeError("private provider") from ValueError("private detail")
        except RuntimeError as error:
            self.assertEqual(generation_failure_reason(error), "sdk_error")
        self.assertEqual(generation_failure_reason(RuntimeError("private")), "unknown_error")

    def test_mixed_valid_and_invalid_citations_still_rejected(self):
        raised, values, _ = self._run_failure(SimpleNamespace(text="Answer [1] [99]"))
        self.assertEqual(values[2:], ["out_of_context_citations", "unavailable"])
        self.assertEqual(raised.failed_answer, "Answer [1] [99]")

    def test_exact_fallback_remains_allowed(self):
        client = Mock()
        client.models.generate_content.return_value = SimpleNamespace(text=FALLBACK_MESSAGE)
        answer = generate_grounded_answer("Unknown?", self.context, "test-model",
                                          api_key="private-key", client=client)
        self.assertEqual(answer, FALLBACK_MESSAGE)

    def test_follow_up_history_citations_do_not_shadow_current_mapping(self):
        history = [SimpleNamespace(role="assistant", content="Old answer [7] and `code [8]`", citations=[])]
        question = _question_with_history("Reference code?", history)
        self.assertNotIn("Old answer [7]", question)
        self.assertIn("`code [8]`", question)
        self.assertEqual(remove_citation_markers("See [1](https://example.org) and fact [2]."),
                         "See [1](https://example.org) and fact .")
        context = build_context([
            {"chunk_id": "c0", "text": "Other fact", "score": 0.9},
            {"chunk_id": "c1", "text": "NET-RAG-103-2026", "score": 0.8},
        ], 100)
        self.assertEqual([item.citation_id for item in context.citations], [1, 2])
        client = Mock()
        client.models.generate_content.return_value = SimpleNamespace(text="NET-RAG-103-2026 [2]")
        self.assertEqual(generate_grounded_answer(question, context, "test-model",
                                                  api_key="private-key", client=client), "NET-RAG-103-2026 [2]")

    def test_sdk_error_with_http_status(self):
        error = ValueError("sensitive SDK detail")
        error.status_code = 429
        raised, values, client = self._run_failure(error=error)
        self.assertEqual(values[2:], ["sdk_error", "429"])
        self.assertIs(type(raised), RuntimeError)
        client.models.generate_content.assert_called_once()

    def test_unknown_response_parsing_error(self):
        class BrokenResponse:
            @property
            def text(self):
                raise ValueError("private response detail")

        raised, values, _ = self._run_failure(BrokenResponse())
        self.assertEqual(values[2:], ["unknown_error", "unavailable"])
        self.assertIs(type(raised), RuntimeError)
        self.assertEqual(generation_failure_reason(raised), "unknown_error")

    def test_transient_sdk_error_preserves_exception_behavior(self):
        raised, values, client = self._run_failure(error=TimeoutError("private timeout"))
        self.assertEqual(values[2:], ["sdk_error", "unavailable"])
        self.assertIsInstance(raised, GeminiUnavailableError)
        self.assertEqual(client.models.generate_content.call_count, 2)

    def test_untrusted_status_is_not_logged(self):
        error = ValueError("private SDK detail")
        error.status_code = "429 secret-token"
        _, values, _ = self._run_failure(error=error)
        self.assertEqual(values[2:], ["sdk_error", "unavailable"])

    def test_nested_http_status_preserves_transient_classification(self):
        error = ValueError("private SDK detail")
        error.response = SimpleNamespace(status_code=503)
        raised, values, client = self._run_failure(error=error)
        self.assertEqual(values[2:], ["sdk_error", "503"])
        self.assertIsInstance(raised, GeminiUnavailableError)
        client.models.generate_content.assert_called_once()


if __name__ == "__main__":
    unittest.main()
