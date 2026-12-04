"""Coordinate conversation persistence, scoped retrieval, and grounded answers."""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4
import os

from src.chat.calculator import CalculationError, calculate, extract_calculation_expression
from src.chat.models import ConversationRecord, MessageRecord
from src.chat.repository import ConversationRepository
from src.config import load_config
from src.embeddings.embedder import Embedder, MODEL_DIMENSIONS
from src.llm.gemini import GeminiUnavailableError, generate_grounded_answer
from src.knowledge.service import GUIDE_DOCUMENT_ID, GUIDE_SOURCE, KnowledgeService
from src.prompts.context_builder import ContextBundle, build_context, referenced_citation_ids
from src.retrieval.retriever import FALLBACK_MESSAGE, Retriever
from src.storage.database import StorageDatabase
from src.storage.document_service import DocumentStorageService, create_document_storage
from src.storage.models import DocumentStatus
from src.vectordb.vector_store import PersistentVectorStore
from src.utils.helpers import get_logger


GENERATION_FAILURE_MESSAGE = "Không thể tạo câu trả lời lúc này. Vui lòng thử lại sau."
PARTIAL_COVERAGE_MESSAGE = (
    "Lưu ý: Câu trả lời chỉ dựa trên các đoạn truy xuất từ tài liệu đã chọn; "
    "phạm vi có thể chưa bao phủ toàn bộ tài liệu."
)
HISTORY_LIMIT = 6
logger = get_logger("chat")


@dataclass(frozen=True)
class ChatResult:
    conversation: ConversationRecord
    user_message: MessageRecord
    assistant_message: MessageRecord


class ChatService:
    """Provide user-isolated document chat without changing RAG Core behavior."""

    def __init__(
        self,
        config: Mapping[str, Mapping[str, Any]],
        storage_service: DocumentStorageService,
        repository: ConversationRepository,
        embedder_factory: Callable[[str], Embedder] = Embedder,
        vector_store_factory: Callable[..., PersistentVectorStore] = PersistentVectorStore,
        answer_generator: Callable[[str, ContextBundle], str] | None = None,
    ) -> None:
        self.config = config
        self.storage_service = storage_service
        self.repository = repository
        self.embedder_factory = embedder_factory
        self.vector_store_factory = vector_store_factory
        self.answer_generator = answer_generator or self._generate_answer

    def create_conversation(self, user_id: str, title: str) -> ConversationRecord:
        """Create a user-owned conversation with a bounded title."""
        timestamp = _now()
        conversation = ConversationRecord(
            id=str(uuid4()),
            user_id=user_id,
            title=_clean_title(title),
            created_at=timestamp,
            updated_at=timestamp,
            deleted_at=None,
        )
        self.repository.create(conversation)
        return conversation

    def ask(
        self,
        user_id: str,
        question: str,
        document_ids: Sequence[str],
        conversation_id: str | None = None,
        calculation_expression: str | None = None,
    ) -> ChatResult:
        """Persist a question and its safe calculated or grounded response."""
        clean_question = _clean_question(question)
        effective_expression = calculation_expression or extract_calculation_expression(
            clean_question
        )
        documents = [] if effective_expression is not None or not document_ids else self._selected_documents(user_id, document_ids)
        conversation = self._resolve_conversation(user_id, conversation_id, clean_question)
        history = self.repository.list_messages(conversation.id, user_id)[-HISTORY_LIMIT:]
        user_message = _new_message(conversation.id, "user", clean_question, [])
        self.repository.add_message(user_message)
        if effective_expression is not None:
            assistant_message = self._calculation_message(conversation.id, effective_expression)
        elif not document_ids:
            assistant_message = self._system_message(conversation.id, clean_question, history)
        else:
            assistant_message = self._grounded_message(
                conversation.id, clean_question, history, documents, user_id
            )
        self.repository.add_message(assistant_message)
        return ChatResult(conversation, user_message, assistant_message)

    def _selected_documents(self, user_id: str, document_ids: Sequence[str]) -> list:
        unique_ids = list(dict.fromkeys(document_ids))
        if not unique_ids:
            raise ValueError("At least one indexed document must be selected")
        documents = []
        for document_id in unique_ids:
            document = self.storage_service.get_document(document_id, user_id)
            if document is None or document.status != DocumentStatus.INDEXED:
                raise LookupError("Selected document was not found or is not indexed")
            documents.append(document)
        return documents

    def _resolve_conversation(
        self,
        user_id: str,
        conversation_id: str | None,
        question: str,
    ) -> ConversationRecord:
        if conversation_id is None:
            return self.create_conversation(user_id, question)
        conversation = self.repository.get(conversation_id, user_id)
        if conversation is None:
            raise LookupError("Conversation was not found")
        return conversation

    def _grounded_message(
        self,
        conversation_id: str,
        question: str,
        history: Sequence[MessageRecord],
        documents: Sequence,
        user_id: str,
    ) -> MessageRecord:
        retrieval_query = _retrieval_query(question, history)
        hits = self._retrieve(retrieval_query, user_id, [document.id for document in documents])
        context = build_context(
            Retriever(float(self.config["retrieval"]["min_score"])).filter_hits(
                hits, int(self.config["retrieval"]["top_k"])
            ),
            token_budget=int(self.config["prompts"]["context_token_budget"]),
        )
        citations = _validated_citations(context, documents)
        if not context.text or not citations:
            return _new_message(conversation_id, "assistant", FALLBACK_MESSAGE, [])
        try:
            answer = self.answer_generator(_question_with_history(question, history), context)
        except GeminiUnavailableError as error:
            logger.warning("chat_generation_unavailable route=document error_type=%s", type(error.__cause__).__name__)
            return _extractive_message(conversation_id, citations)
        except RuntimeError as error:
            logger.error("chat_generation_failed route=document error_type=%s", type(error).__name__)
            return _new_message(conversation_id, "assistant", GENERATION_FAILURE_MESSAGE, [])
        return _generated_message(conversation_id, answer, citations, "document")

    def _system_message(self, conversation_id: str, question: str, history: Sequence[MessageRecord]) -> MessageRecord:
        hits = KnowledgeService(self.config).search(question)
        context = build_context(Retriever(float(self.config["retrieval"]["min_score"])).filter_hits(hits, int(self.config["retrieval"]["top_k"])), token_budget=int(self.config["prompts"]["context_token_budget"]))
        citations = _validated_citations(context, [])
        if not context.text or not citations:
            return _new_message(conversation_id, "assistant", FALLBACK_MESSAGE, [])
        try:
            answer = self.answer_generator(_question_with_history(question, history), context)
        except GeminiUnavailableError as error:
            logger.warning("chat_generation_unavailable route=system error_type=%s", type(error.__cause__).__name__)
            return _extractive_message(conversation_id, citations)
        except RuntimeError as error:
            logger.error("chat_generation_failed route=system error_type=%s", type(error).__name__)
            return _new_message(conversation_id, "assistant", GENERATION_FAILURE_MESSAGE, [])
        return _generated_message(conversation_id, answer, citations, "system")

    def _retrieve(self, question: str, user_id: str, document_ids: list[str]) -> list[dict]:
        embedder = self.embedder_factory(str(self.config["models"]["embedding"]))
        vector_store = self._create_vector_store(embedder.expected_dimension)
        try:
            vector = embedder.embed_query(question)
            return vector_store.search_documents(
                vector,
                int(self.config["retrieval"]["top_k"]),
                user_id,
                document_ids,
            )
        finally:
            vector_store.close()

    def _create_vector_store(self, dimension: int) -> PersistentVectorStore:
        application = self.config["application"]
        return self.vector_store_factory(
            storage_path=application["vector_storage_path"],
            metadata_path=application["vector_storage_path"],
            collection_name=application["vector_collection_name"],
            model_name=self.config["models"]["embedding"],
            vector_dimension=dimension,
            backend="local",
        )

    def _generate_answer(self, question: str, context: ContextBundle) -> str:
        return generate_grounded_answer(
            question,
            context,
            model_name=os.getenv("GEMINI_MODEL", str(self.config["models"]["gemini"])),
            timeout_seconds=int(self.config["llm"]["timeout_seconds"]),
        )

    @staticmethod
    def _calculation_message(conversation_id: str, expression: str) -> MessageRecord:
        try:
            result = calculate(expression)
        except CalculationError as error:
            return _new_message(conversation_id, "assistant", f"Không thể tính biểu thức: {error}", [])
        return _new_message(conversation_id, "assistant", f"Kết quả số học đã xác minh: {result}", [])


def create_chat_service(
    config: Mapping[str, Mapping[str, Any]] | None = None,
    storage_service: DocumentStorageService | None = None,
) -> ChatService:
    """Build chat services without loading models or opening Qdrant."""
    resolved_config = config if config is not None else load_config()
    database = StorageDatabase(resolved_config["application"]["storage_path"])
    return ChatService(
        resolved_config,
        storage_service or create_document_storage(resolved_config),
        ConversationRepository(database),
    )


def _validated_citations(context: ContextBundle, documents: Sequence) -> list[dict]:
    document_names = {document.id: document.original_filename for document in documents}
    citations = []
    for citation in context.citations:
        metadata = citation.metadata
        document_id = metadata.get("document_id")
        text = citation.excerpt
        is_system_guide = document_id == GUIDE_DOCUMENT_ID and metadata.get("filename") == GUIDE_SOURCE
        if (document_id not in document_names and not is_system_guide) or not text.strip():
            continue
        citations.append({
            "citation_id": citation.citation_id,
            "document_id": document_id,
            "filename": str(metadata.get("filename") or document_names.get(document_id, GUIDE_SOURCE)),
            "excerpt": text[:500],
            "page": metadata.get("page"),
            "section": metadata.get("section"),
            "chunk_id": metadata.get("chunk_id"),
        })
    return citations


def _extractive_message(conversation_id: str, citations: list[dict]) -> MessageRecord:
    """Return only cited excerpts when Gemini transport is temporarily unavailable."""
    lines = ["Trích xuất từ tài liệu (Gemini tạm thời không khả dụng):"]
    lines.extend(f"[{item['citation_id']}] {item['excerpt']}" for item in citations)
    return _new_message(conversation_id, "assistant", "\n".join(lines), citations)


def _generated_message(
    conversation_id: str, answer: str, citations: list[dict], route: str
) -> MessageRecord:
    if answer == FALLBACK_MESSAGE:
        return _new_message(conversation_id, "assistant", FALLBACK_MESSAGE, [])
    used_ids = referenced_citation_ids(answer)
    valid_ids = {citation["citation_id"] for citation in citations}
    if not used_ids or not used_ids.issubset(valid_ids):
        logger.warning("chat_citations_invalid route=%s", route)
        return _new_message(conversation_id, "assistant", GENERATION_FAILURE_MESSAGE, [])
    referenced = [citation for citation in citations if citation["citation_id"] in used_ids]
    return _new_message(
        conversation_id, "assistant", f"{answer}\n\n{PARTIAL_COVERAGE_MESSAGE}", referenced
    )


def _question_with_history(question: str, history: Sequence[MessageRecord]) -> str:
    if not history:
        return question
    entries = [f"{message.role}: {message.content[:500]}" for message in history]
    history_text = "\n".join(entries)
    return f"LỊCH SỬ HỘI THOẠI:\n{history_text}\n\nCÂU HỎI HIỆN TẠI: {question}"


def _retrieval_query(question: str, history: Sequence[MessageRecord]) -> str:
    """Add recent grounded context so short follow-ups retain their referent."""
    if not history:
        return question
    recent = [message.content[:300] for message in history[-4:]]
    for message in history[-4:]:
        recent.extend(
            str(citation.get("excerpt", ""))[:300]
            for citation in message.citations
        )
    return f"{' '.join(recent)} {question}"


def _clean_question(question: str) -> str:
    if not isinstance(question, str) or not question.strip() or len(question) > 4_000:
        raise ValueError("Question must contain at most 4000 characters")
    return question.strip()


def _clean_title(value: str) -> str:
    return value.strip()[:120] or "Cuộc hội thoại mới"


def _new_message(conversation_id: str, role: str, content: str, citations: list[dict]) -> MessageRecord:
    return MessageRecord(str(uuid4()), conversation_id, role, content, citations, _now())


def _now() -> datetime:
    return datetime.now(timezone.utc)
