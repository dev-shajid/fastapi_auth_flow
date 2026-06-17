"""
core/result.py — the unified shape every strategy resolves to.

This is the Python equivalent of the JS object:

    { provider, user: { id, email, name, picture, emailVerified }, raw }

Using dataclasses instead of plain dicts gives you autocomplete, type
checking, and a single place to see the contract every strategy follows.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class AuthUser:
    """Normalized user info — same fields regardless of provider."""

    id: str
    email: str | None = None
    name: str | None = None
    picture: str | None = None
    email_verified: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "email": self.email,
            "name": self.name,
            "picture": self.picture,
            "emailVerified": self.email_verified,  # camelCase to match the JS package's wire shape
        }


@dataclass(frozen=True, slots=True)
class AuthResult:
    """
    What every strategy's `authenticate()` resolves to.

    `raw` carries the untouched provider payload (Google profile + tokens,
    your DB row, etc.) for anything the normalized `user` doesn't cover.
    """

    provider: str
    user: AuthUser
    raw: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "user": self.user.to_dict(),
            "raw": self.raw,
        }
