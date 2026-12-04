"""Request and response schemas for local account authentication."""
from datetime import datetime

from pydantic import BaseModel


class RegistrationRequest(BaseModel):
    """Credentials required to create a local account."""

    email: str
    password: str


class LoginRequest(BaseModel):
    """Credentials required to create a local session."""

    email: str
    password: str


class UserResponse(BaseModel):
    """Public account metadata without password material."""

    id: str
    email: str
    created_at: datetime


class LoginResponse(BaseModel):
    """Bearer token and expiry returned after successful login."""

    access_token: str
    token_type: str
    expires_at: datetime
    user: UserResponse
