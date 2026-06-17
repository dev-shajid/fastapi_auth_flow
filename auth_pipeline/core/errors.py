"""
core/errors.py — the single error type every strategy should raise.
"""
from __future__ import annotations


class AuthError(Exception):
    """
    Raised by any strategy when authentication fails for a known reason.

    AuthKit catches this (or wraps unknown exceptions into it) and forwards
    a consistent shape to your `on_error` hook / FastAPI exception handler.

    Attributes:
        message: Human-readable description.
        status:  HTTP status to respond with (default 401).
        code:    Machine-readable code, e.g. "INVALID_CREDENTIALS".
        cause:   Original exception, if any (e.g. an httpx error).
    """

    def __init__(
        self,
        message: str,
        *,
        status: int = 401,
        code: str = "AUTH_ERROR",
        cause: Exception | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code
        self.cause = cause

    def __repr__(self) -> str:
        return f"AuthError(message={self.message!r}, status={self.status}, code={self.code!r})"
