"""Explicit authentication errors safe for API translation."""


class AuthenticationError(RuntimeError):
    """Base error for account and session operations."""


class RegistrationError(AuthenticationError):
    """Raised for unsafe or duplicate registration input."""


class InvalidCredentialsError(AuthenticationError):
    """Raised when credentials cannot authenticate an account."""


class InvalidSessionError(AuthenticationError):
    """Raised for missing, expired, revoked, or unknown sessions."""
