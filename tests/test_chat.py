from copy import deepcopy
import tempfile
import unittest

from src.auth.service import create_authentication_service
from src.chat.calculator import CalculationError, calculate
from src.chat.service import GENERATION_FAILURE_MESSAGE, PARTIAL_COVERAGE_MESSAGE, ChatService
from src.llm.gemini import GeminiUnavailableError
from src.config import load_config
from src.storage.document_service import create_document_storage
from src.storage.models import DocumentStatus
from src.storage.database import StorageDatabase
from src.chat.repository import ConversationRepository


class FakeEmbedder:
    expected_dimension = 384
    last_query = ''

    def __init__(self, model_name: str) -> None:
        self.model_name = model_name

    def embed_query(self, question: str) -> list[float]:
        type(self).last_query = question
        return [1.0] + [0.0] * 383


class FakeVectorStore:
    last_user_id = None
    last_document_ids = None
    hits = []

    def __init__(self, **kwargs) -> None:
        pass

    def search_documents(self, vector, top_k, user_id, document_ids):
        type(self).last_user_id = user_id
        type(self).last_document_ids = list(document_ids)
        return list(type(self).hits)

    def close(self) -> None:
        pass


class ChatServiceTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.config = deepcopy(load_config())
        self.config['application']['storage_path'] = self.directory.name
        self.config['application']['vector_storage_path'] = f'{self.directory.name}/vectors'
        self.auth = create_authentication_service(self.config)
        self.user = self.auth.register('chat@example.com', 'secure-pass-123')
        self.other = self.auth.register('other@example.com', 'secure-pass-123')
        self.storage = create_document_storage(self.config)
        self.repository = ConversationRepository(StorageDatabase(self.directory.name))
        self.generated_questions = []
        self.service = ChatService(
            self.config, self.storage, self.repository, FakeEmbedder, FakeVectorStore,
            answer_generator=self._answer,
        )

    def tearDown(self):
        self.directory.cleanup()

    def test_calculator_supports_decimal_parentheses_and_percentage(self):
        self.assertEqual(calculate('(10.5 + 5) * 20%'), '3.1')
        self.assertEqual(calculate('1250000 * 12%'), '150000')
        self.assertEqual(calculate('-2.5 + 2.5'), '0')
        self.assertEqual(calculate('1000000000000000'), '1000000000000000')
        with self.assertRaises(CalculationError):
            calculate('1 / 0')
        with self.assertRaises(CalculationError):
            calculate('__import__("os")')

    def test_persists_scoped_multi_document_chat_and_follow_up(self):
        first = self._indexed_document('first.txt', b'first')
        second = self._indexed_document('second.txt', b'second')
        FakeVectorStore.hits = [
            self._hit(first, 'FIRST_FACT: one'),
            self._hit(second, 'SECOND_FACT: two'),
        ]

        result = self.service.ask(self.user.id, 'What are the facts?', [first.id, second.id])
        follow_up = self.service.ask(
            self.user.id, 'Explain the first fact', [first.id], result.conversation.id
        )
        history = self.repository.list_messages(result.conversation.id, self.user.id)

        self.assertEqual(FakeVectorStore.last_user_id, self.user.id)
        self.assertEqual(FakeVectorStore.last_document_ids, [first.id])
        self.assertEqual(len(result.assistant_message.citations), 2)
        self.assertIn(PARTIAL_COVERAGE_MESSAGE, result.assistant_message.content)
        self.assertEqual(
            {item['document_id'] for item in result.assistant_message.citations},
            {first.id, second.id},
        )
        self.assertIn('LỊCH SỬ HỘI THOẠI', self.generated_questions[-1])
        self.assertIn('FIRST_FACT', FakeEmbedder.last_query)
        self.assertEqual(len(history), 4)
        self.assertEqual(follow_up.assistant_message.role, 'assistant')

    def test_rejects_other_user_document_and_conversation(self):
        document = self._indexed_document('owned.txt', b'owned')
        conversation = self.service.create_conversation(self.user.id, 'Private')

        with self.assertRaises(LookupError):
            self.service.ask(self.other.id, 'Question', [document.id])
        with self.assertRaises(LookupError):
            self.service.ask(self.other.id, 'Question', [], conversation.id, '1 + 1')

    def test_reports_insufficient_evidence_and_generator_failure(self):
        document = self._indexed_document('empty.txt', b'empty')
        FakeVectorStore.hits = []
        insufficient = self.service.ask(self.user.id, 'Unknown?', [document.id])
        self.assertEqual(insufficient.assistant_message.content, 'Không tìm thấy đủ thông tin trong tài liệu được cung cấp.')

        FakeVectorStore.hits = [self._hit(document, 'KNOWN_FACT')]
        self.service.answer_generator = lambda question, context: (_ for _ in ()).throw(RuntimeError())
        failed = self.service.ask(self.user.id, 'Known?', [document.id])
        self.assertEqual(failed.assistant_message.content, GENERATION_FAILURE_MESSAGE)
        self.assertEqual(failed.assistant_message.citations, [])

    def test_persists_verified_calculation_without_documents(self):
        result = self.service.ask(self.user.id, 'Calculate this', [], calculation_expression='50% * (10 + 2)')
        messages = self.repository.list_messages(result.conversation.id, self.user.id)
        self.assertEqual(result.assistant_message.content, 'Kết quả số học đã xác minh: 6')
        self.assertEqual(len(messages), 2)

    def test_temporary_gemini_failure_returns_only_cited_excerpts(self):
        document = self._indexed_document('facts.txt', b'facts')
        FakeVectorStore.hits = [self._hit(document, 'MySQL PostgreSQL SQLite')]
        self.service.answer_generator = lambda question, context: (_ for _ in ()).throw(GeminiUnavailableError())

        result = self.service.ask(self.user.id, 'Which databases?', [document.id])
        persisted = self.repository.list_messages(result.conversation.id, self.user.id)

        self.assertIn('Trích xuất từ tài liệu', result.assistant_message.content)
        self.assertIn('[1] MySQL PostgreSQL SQLite', result.assistant_message.content)
        self.assertEqual(result.assistant_message.citations[0]['document_id'], document.id)
        self.assertEqual(result.assistant_message.citations[0]['page'], 1)
        self.assertEqual(persisted[-1].content, result.assistant_message.content)

    def test_explicit_vietnamese_calculation_request_uses_calculator(self):
        result = self.service.ask(self.user.id, 'Tính (12 + 8) * 15%', [])
        self.assertEqual(result.assistant_message.content, 'Kết quả số học đã xác minh: 3')

    def _indexed_document(self, filename: str, content: bytes):
        document = self.storage.store_document(filename, content, owner_id=self.user.id)
        self.storage.repository.mark_indexed(document.id, self.user.id, 1)
        return self.storage.get_document(document.id, self.user.id)

    @staticmethod
    def _hit(document, text: str) -> dict:
        return {
            'score': 0.99, 'text': text, 'document_id': document.id,
            'filename': document.original_filename, 'source': document.original_filename,
            'page': 1, 'section': None, 'chunk_id': f'{document.id}:c0',
        }

    def _answer(self, question, context):
        self.generated_questions.append(question)
        return 'Grounded answer [1]'
