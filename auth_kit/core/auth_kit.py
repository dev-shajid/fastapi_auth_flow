"""
core/auth_kit.py — wires any number of strategies to FastAPI routes with a
single, unified result shape and a single hook for "what happens after".

Usage:

    auth_kit = AuthKit(
        strategies={"google": google_strategy, "credentials": credentials_strategy},
        on_authenticate=my_on_authenticate,   # async def(result, request) -> Response
        on_error=my_on_error,                 # optional, async def(err, request) -> Response
    )

    @app.get("/auth/google")
    async def google_start(request: Request):
        return await auth_kit.initiate("google", request)

    @app.get("/auth/google/callback")
    async def google_callback(request: Request):
        return await auth_kit.complete("google", request)

    @app.post("/auth/login")
    async def login(request: Request):
        return await auth_kit.complete("credentials", request)

Both routes funnel into the SAME on_authenticate hook with the SAME shape —
that's the entire point. Add a "github" strategy later and on_authenticate
doesn't change at all.
"""
from __future__ import annotations

from typing import Awaitable, Callable

from fastapi import Request
from fastapi.responses import JSONResponse, Response

from .base_strategy import BaseStrategy
from .errors import AuthError
from .result import AuthResult

OnAuthenticate = Callable[[AuthResult, Request], Awaitable[Response]]
OnError = Callable[[AuthError, Request], Awaitable[Response]]


class AuthKit:
    def __init__(
        self,
        *,
        strategies: dict[str, BaseStrategy] | None = None,
        on_authenticate: OnAuthenticate,
        on_error: OnError | None = None,
    ) -> None:
        """
        Args:
            strategies: Map of strategy name -> strategy instance,
                e.g. {"google": google_strategy, "credentials": credentials_strategy}.
            on_authenticate: Called after ANY strategy succeeds. This is
                where you persist users, issue your own session/JWT, set
                cookies — total control, every time, same shape every time.
            on_error: Called on failure. Defaults to a generic JSON error response.
        """
        if on_authenticate is None:
            raise ValueError("AuthKit: on_authenticate callback is required")

        self.strategies: dict[str, BaseStrategy] = strategies or {}
        self.on_authenticate = on_authenticate
        self.on_error = on_error or self._default_error_handler

    def use(self, name: str, strategy: BaseStrategy) -> "AuthKit":
        """Register an additional strategy after construction."""
        self.strategies[name] = strategy
        return self

    async def initiate(self, name: str, request: Request) -> Response:
        """
        Starts a strategy's flow. For OAuth: redirects to the provider's
        consent screen. For credentials: typically an informational response.
        """
        try:
            strategy = self._get_strategy(name)
            return await strategy.initiate(request)
        except Exception as error:  # noqa: BLE001 — intentionally broad, see _to_auth_error
            auth_error = self._to_auth_error(error, name)
            return await self.on_error(auth_error, request)

    async def complete(self, name: str, request: Request) -> Response:
        """
        Completes a strategy's flow and calls on_authenticate with the
        unified result. This is the ONLY place behavior diverges per
        request, and it diverges in YOUR code, not in this package.
        """
        try:
            strategy = self._get_strategy(name)
            result = await strategy.authenticate(request)
            return await self.on_authenticate(result, request)
        except Exception as error:  # noqa: BLE001
            auth_error = self._to_auth_error(error, name)
            return await self.on_error(auth_error, request)

    # ── internals ────────────────────────────────────────────────────

    def _get_strategy(self, name: str) -> BaseStrategy:
        strategy = self.strategies.get(name)
        if strategy is None:
            registered = ", ".join(self.strategies) or "(none)"
            raise AuthError(
                f'AuthKit: no strategy registered for "{name}". Registered: {registered}',
                status=500,
                code="UNKNOWN_STRATEGY",
            )
        return strategy

    def _to_auth_error(self, error: Exception, strategy_name: str) -> AuthError:
        if isinstance(error, AuthError):
            return error
        return AuthError(
            str(error) or f"{strategy_name} authentication failed",
            status=500,
            code="STRATEGY_ERROR",
            cause=error,
        )

    async def _default_error_handler(self, err: AuthError, request: Request) -> Response:
        return JSONResponse(
            status_code=err.status,
            content={"error": err.message, "code": err.code},
        )
