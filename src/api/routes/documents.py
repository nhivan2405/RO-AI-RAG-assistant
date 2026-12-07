"""Authenticated document upload and indexing endpoints."""
from collections.abc import Iterator

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from src.api.dependencies import (
    get_current_user,
    get_document_index_service,
    get_document_storage_service,
)
from src.api.schemas.documents import (
    DocumentListResponse,
    DocumentOperationResponse,
    DocumentResponse,
)
from src.auth.models import UserRecord
from src.indexing.service import DocumentIndexService
from src.storage.document_service import DocumentStorageService
from src.storage.exceptions import DocumentValidationError, StorageLimitError
from src.storage.models import DocumentRecord, DocumentStatus


router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("", response_model=DocumentOperationResponse)
async def upload_document(
    file: UploadFile = File(...),
    user: UserRecord = Depends(get_current_user),
    storage_service: DocumentStorageService = Depends(get_document_storage_service),
) -> DocumentOperationResponse:
    """Persist a user-owned original file and reuse an active duplicate safely."""
    try:
        document, reused = storage_service.store_or_reuse_stream_document(
            file.filename or "",
            _read_upload_chunks(
                file,
                storage_service.settings.upload_chunk_size_bytes,
            ),
            file.content_type,
            user.id,
        )
    except DocumentValidationError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error),
        ) from error
    except StorageLimitError as error:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=str(error),
        ) from error
    except OSError as error:
        raise HTTPException(
            status_code=status.HTTP_507_INSUFFICIENT_STORAGE,
            detail="Document storage is unavailable",
        ) from error
    return DocumentOperationResponse(document=_to_response(document), reused=reused)


@router.get("", response_model=DocumentListResponse)
def list_documents(
    user: UserRecord = Depends(get_current_user),
    storage_service: DocumentStorageService = Depends(get_document_storage_service),
) -> DocumentListResponse:
    """List only non-deleted documents owned by the current user."""
    documents = storage_service.repository.list_for_owner(user.id)
    return DocumentListResponse(
        documents=[_to_response(document) for document in documents]
    )


@router.get("/{document_id}", response_model=DocumentResponse)
def get_document(
    document_id: str,
    user: UserRecord = Depends(get_current_user),
    storage_service: DocumentStorageService = Depends(get_document_storage_service),
) -> DocumentResponse:
    """Return metadata for one owned document."""
    document = storage_service.get_document(document_id, user.id)
    if document is None or document.status == DocumentStatus.DELETED:
        raise _not_found_error()
    return _to_response(document)


@router.post("/{document_id}/index", response_model=DocumentOperationResponse)
def index_document(
    document_id: str,
    user: UserRecord = Depends(get_current_user),
    index_service: DocumentIndexService = Depends(get_document_index_service),
) -> DocumentOperationResponse:
    """Index or retry one owned document synchronously."""
    try:
        result = index_service.index_document(document_id, user.id)
    except LookupError as error:
        raise _not_found_error() from error
    except (RuntimeError, ValueError, OSError) as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Document indexing failed",
        ) from error
    return DocumentOperationResponse(
        document=_to_response(result.document),
        reused=result.reused,
    )


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: str,
    user: UserRecord = Depends(get_current_user),
    index_service: DocumentIndexService = Depends(get_document_index_service),
) -> None:
    """Clean owned vectors then soft-delete document metadata."""
    try:
        if not index_service.delete_document(document_id, user.id):
            raise _not_found_error()
    except LookupError as error:
        raise _not_found_error() from error
    except (RuntimeError, ValueError, OSError) as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Document deletion failed",
        ) from error


def _to_response(document: DocumentRecord) -> DocumentResponse:
    return DocumentResponse(
        id=document.id,
        filename=document.original_filename,
        mime_type=document.mime_type,
        size_bytes=document.size_bytes,
        status=document.status.value,
        index_chunk_count=document.index_chunk_count,
        indexed_at=document.indexed_at,
        created_at=document.created_at,
        updated_at=document.updated_at,
    )


def _not_found_error() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Document was not found",
    )


def _read_upload_chunks(file: UploadFile, chunk_size_bytes: int) -> Iterator[bytes]:
    """Read the multipart temporary file in bounded blocks."""
    while chunk := file.file.read(chunk_size_bytes):
        yield chunk
