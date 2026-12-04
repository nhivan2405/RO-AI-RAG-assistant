"""Authentication settings derived from validated project configuration."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class AuthSettings:
    """Non-sensitive settings for revocable local sessions."""

    session_ttl_seconds: int

    @classmethod
    def from_config(cls, config: Mapping[str, Mapping[str, Any]]) -> "AuthSettings":
        """Create authentication settings from validated configuration."""
        return cls(session_ttl_seconds=int(config["auth"]["session_ttl_seconds"]))
