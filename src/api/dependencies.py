"""FastAPI dependencies shared by API routes."""
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from src.api.config import ApiSettings
from src.auth.exceptions import InvalidSessionError
from src.auth.models import UserRecord
from src.auth.service import AuthenticationService
from src.chat.service import ChatService
from src.indexing.service import DocumentIndexService
from src.storage.document_service import DocumentStorageService


bearer_scheme = HTTPBearer(auto_error=False)


def get_api_settings(request: Request) -> ApiSettings:
    """Return settings stored by the application factory."""
    return request.app.state.api_settings


def get_authentication_service(request: Request) -> AuthenticationService:
    """Return authentication services stored by the application factory."""
    return request.app.state.auth_service


def get_document_storage_service(request: Request) -> DocumentStorageService:
    """Return the document storage service owned by the application factory."""
    return request.app.state.document_storage_service


def get_document_index_service(request: Request) -> DocumentIndexService:
    """Return the lazy document indexing service from application state."""
    return request.app.state.document_index_service


def get_chat_service(request: Request) -> ChatService:
    """Return the chat service without creating RAG clients during startup."""
    return request.app.state.chat_service


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    service: AuthenticationService = Depends(get_authentication_service),
) -> UserRecord:
    """Resolve the authenticated user from a bearer session token."""
    if credentials is None:
        raise _unauthorized_error()
    try:
        return service.current_user(credentials.credentials)
    except InvalidSessionError as error:
        raise _unauthorized_error() from error


def get_bearer_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> str:
    """Return a bearer token or reject requests without one."""
    if credentials is None:
        raise _unauthorized_error()
    return credentials.credentials


def _unauthorized_error() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication is required",
        headers={"WWW-Authenticate": "Bearer"},
    )
