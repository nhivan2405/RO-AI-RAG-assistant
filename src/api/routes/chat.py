"""Authenticated endpoints for conversations and grounded document questions."""
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import ValidationError

from src.api.dependencies import get_chat_service, get_current_user
from src.api.schemas.chat import (
    ChatRequest,
    ChatResponse,
    ConversationCreateRequest,
    ConversationHistoryResponse,
    ConversationRenameRequest,
    ConversationResponse,
    MessageResponse,
)
from src.auth.models import UserRecord
from src.chat.models import ConversationRecord, MessageRecord
from src.chat.service import ChatService
from src.utils.helpers import get_logger


router = APIRouter(prefix="/conversations", tags=["chat"])
logger = get_logger("chat_api")


@router.post(
    "",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_conversation(
    request: ConversationCreateRequest,
    user: UserRecord = Depends(get_current_user),
    service: ChatService = Depends(get_chat_service),
) -> ConversationResponse:
    return _conversation_response(service.create_conversation(user.id, request.title))


@router.get("", response_model=list[ConversationResponse])
def list_conversations(
    user: UserRecord = Depends(get_current_user),
    service: ChatService = Depends(get_chat_service),
) -> list[ConversationResponse]:
    conversations = service.repository.list_for_user(user.id)
    return [_conversation_response(item) for item in conversations]


@router.get("/{conversation_id}", response_model=ConversationHistoryResponse)
def conversation_history(
    conversation_id: str,
    user: UserRecord = Depends(get_current_user),
    service: ChatService = Depends(get_chat_service),
) -> ConversationHistoryResponse:
    conversation = service.repository.get(conversation_id, user.id)
    if conversation is None:
        raise _not_found()
    messages = service.repository.list_messages(conversation_id, user.id)
    return ConversationHistoryResponse(
        conversation=_conversation_response(conversation),
        messages=[_message_response(item) for item in messages],
    )


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(
    conversation_id: str,
    user: UserRecord = Depends(get_current_user),
    service: ChatService = Depends(get_chat_service),
) -> Response:
    if not service.repository.delete(conversation_id, user.id):
        raise _not_found()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/{conversation_id}", response_model=ConversationResponse)
def rename_conversation(
    conversation_id: str,
    request: ConversationRenameRequest,
    user: UserRecord = Depends(get_current_user),
    service: ChatService = Depends(get_chat_service),
) -> ConversationResponse:
    try:
        conversation = service.rename_conversation(
            user.id,
            conversation_id,
            request.title,
        )
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error),
        ) from error
    if conversation is None:
        raise _not_found()
    return _conversation_response(conversation)


@router.post("/chat", response_model=ChatResponse)
def chat(
    request: ChatRequest,
    user: UserRecord = Depends(get_current_user),
    service: ChatService = Depends(get_chat_service),
) -> ChatResponse:
    request_id = uuid4().hex
    logger.info(
        "chat_request_started request_id=%s user_id=%s has_documents=%s",
        request_id,
        user.id,
        bool(request.document_ids),
    )
    try:
        result = service.ask(
            user.id,
            request.question,
            request.document_ids,
            request.conversation_id,
            request.calculation_expression,
            request.learning_intent,
        )
    except LookupError as error:
        logger.warning(
            "chat_request_rejected request_id=%s stage=ownership error_type=%s",
            request_id,
            type(error).__name__,
        )
        raise _not_found() from error
    except ValidationError as error:
        logger.error(
            "chat_request_failed request_id=%s stage=dependency_validation "
            "error_type=%s issue_count=%s",
            request_id,
            type(error).__name__,
            len(error.errors()),
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Dịch vụ truy xuất tạm thời không khả dụng.",
            headers={"X-Request-ID": request_id},
        ) from None
    except ValueError as error:
        logger.warning(
            "chat_request_rejected request_id=%s stage=validation error_type=%s",
            request_id,
            type(error).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error),
        ) from error
    logger.info(
        "chat_request_completed request_id=%s assistant_role=%s citation_count=%s",
        request_id,
        result.assistant_message.role,
        len(result.assistant_message.citations),
    )
    return ChatResponse(
        conversation=_conversation_response(result.conversation),
        user_message=_message_response(result.user_message),
        assistant_message=_message_response(result.assistant_message),
    )


def _conversation_response(conversation: ConversationRecord) -> ConversationResponse:
    return ConversationResponse(
        id=conversation.id,
        title=conversation.title,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
    )


def _message_response(message: MessageRecord) -> MessageResponse:
    return MessageResponse(
        id=message.id,
        role=message.role,
        content=message.content,
        citations=message.citations,
        retrieved_chunk_count=message.retrieved_chunk_count,
        created_at=message.created_at,
    )


def _not_found() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Conversation or document was not found",
    )
