"""Local account and session endpoints."""
from fastapi import APIRouter, Depends, HTTPException, Response, status

from src.api.dependencies import (
    get_authentication_service,
    get_bearer_token,
    get_current_user,
)
from src.api.schemas.auth import (
    LoginRequest,
    LoginResponse,
    RegistrationRequest,
    UserResponse,
)
from src.auth.exceptions import (
    InvalidCredentialsError,
    InvalidSessionError,
    RegistrationError,
)
from src.auth.models import UserRecord
from src.auth.service import AuthenticationService


router = APIRouter(prefix="/auth", tags=["authentication"])


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    request: RegistrationRequest,
    service: AuthenticationService = Depends(get_authentication_service),
) -> UserResponse:
    """Register a local user without returning credentials."""
    try:
        user = service.register(request.email, request.password)
    except RegistrationError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error),
        ) from error
    return _to_user_response(user)


@router.post("/login", response_model=LoginResponse)
def login(
    request: LoginRequest,
    service: AuthenticationService = Depends(get_authentication_service),
) -> LoginResponse:
    """Authenticate a local user and return a revocable bearer token."""
    try:
        user, access_token, expires_at = service.login(request.email, request.password)
    except (InvalidCredentialsError, RegistrationError) as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email or password is incorrect",
            headers={"WWW-Authenticate": "Bearer"},
        ) from error
    return LoginResponse(
        access_token=access_token,
        token_type="bearer",
        expires_at=expires_at,
        user=_to_user_response(user),
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    user: UserRecord = Depends(get_current_user),
    service: AuthenticationService = Depends(get_authentication_service),
    token: str = Depends(get_bearer_token),
) -> Response:
    """Revoke the current user's bearer session."""
    del user
    try:
        service.logout(token)
    except InvalidSessionError as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication is required",
        ) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=UserResponse)
def get_me(user: UserRecord = Depends(get_current_user)) -> UserResponse:
    """Return the account identified by the current bearer session."""
    return _to_user_response(user)


def _to_user_response(user: UserRecord) -> UserResponse:
    return UserResponse(id=user.id, email=user.email, created_at=user.created_at)
