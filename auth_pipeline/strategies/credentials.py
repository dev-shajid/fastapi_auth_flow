"""
strategies/credentials.py — email/password auth with full control over storage.

This strategy does NOT touch your database. You provide a `verify`
coroutine that looks up the user however you want (Postgres, MongoDB, an
in-memory dict, anything) and this strategy handles request-parsing +
password-comparison plumbing, normalizing the result into AuthResult.

Usage:

    credentials = CredentialsStrategy(
        verify=verify_user,   # async def verify_user(email, password, request) -> dict | None
    )

For SIGNUP, use `CredentialsStrategy.hash_password(...)` to create the hash
you store, then write your own /auth/signup route — signup is a write
operation specific to your schema, so it intentionally isn't abstracted
here. This strategy only covers the "verify and log in" half.
"""
from __future__ import annotations

from typing import Any, Awaitable, Callable

import bcrypt
from fastapi import Request
from fastapi.responses import JSONResponse, Response

from ..core.base_strategy import BaseStrategy
from ..core.errors import AuthError
from ..core.result import AuthResult, AuthUser

VerifyFn = Callable[[str, str, Request], Awaitable[dict[str, Any] | None]]


class CredentialsStrategy(BaseStrategy):
    name = "credentials"

    def __init__(
        self,
        *,
        verify: VerifyFn,
        email_field: str = "email",
        password_field: str = "password",
    ) -> None:
        """
        Args:
            verify: Your lookup + password-check coroutine. Signature:
                async def verify(email: str, password: str, request: Request) -> dict | None
                Return a user dict (any shape; merged into result.user) or
                None if invalid.
            email_field: JSON body key for email (default "email").
            password_field: JSON body key for password (default "password").
        """
        if not callable(verify):
            raise ValueError("CredentialsStrategy: `verify` callable is required")

        self.verify = verify
        self.email_field = email_field
        self.password_field = password_field

    # Credentials auth has nothing to "initiate" — the client just POSTs
    # directly to the complete() route. Implemented anyway so AuthKit's
    # interface stays uniform across strategies.
    async def initiate(self, request: Request) -> Response:
        return JSONResponse(
            status_code=405,
            content={
                "error": "CredentialsStrategy has no initiate step — "
                "POST credentials directly to the callback route."
            },
        )

    async def authenticate(self, request: Request) -> AuthResult:
        body = await request.json()
        email = body.get(self.email_field)
        password = body.get(self.password_field)

        if not email or not password:
            raise AuthError(
                f"{self.email_field} and {self.password_field} are required",
                status=400,
                code="MISSING_CREDENTIALS",
            )

        try:
            user_record = await self.verify(email, password, request)
        except Exception as error:
            # A raised error from verify() is an internal failure, not "wrong
            # password" — keeps DB errors from leaking as 401s.
            raise AuthError(
                "Credential verification failed", status=500, code="VERIFY_FN_ERROR", cause=error
            ) from error

        if not user_record:
            raise AuthError("Invalid email or password", status=401, code="INVALID_CREDENTIALS")

        user = AuthUser(
            id=user_record["id"],
            email=user_record.get("email", email),
            name=user_record.get("name"),
            picture=user_record.get("picture"),
            email_verified=user_record.get("emailVerified", user_record.get("email_verified", False)),
        )
        return AuthResult(provider=self.name, user=user, raw=user_record)

    # ── static password helpers ─────────────────────────────────────
    # Exposed so your signup route and this strategy use identical hashing,
    # without forcing you to pick a bcrypt wrapper yourself.

    @staticmethod
    def hash_password(password: str, rounds: int = 12) -> str:
        """Hash a plaintext password for storage."""
        salt = bcrypt.gensalt(rounds=rounds)
        return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")

    @staticmethod
    def verify_password(password: str, hashed: str) -> bool:
        """Compare a plaintext password against a stored hash."""
        return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))
