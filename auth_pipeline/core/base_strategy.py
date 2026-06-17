"""
core/base_strategy.py — the contract every auth strategy must follow.

Unlike the JS version (which relies on duck typing), Python's ABC makes
this a real enforced interface — subclasses that don't implement both
methods can't even be instantiated.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import ClassVar

from fastapi import Request
from fastapi.responses import Response

from .result import AuthResult


class BaseStrategy(ABC):
    """
    Every strategy must implement `initiate()` and `authenticate()` and
    resolve `authenticate()` to an `AuthResult`.

    `initiate()` — called on the "start" route (e.g. GET /auth/google).
        OAuth strategies return a RedirectResponse to the provider's
        consent screen. Strategies with nothing to "start" (credentials)
        can return a simple informational response.

    `authenticate()` — called on the "complete" route (e.g.
        GET /auth/google/callback or POST /auth/login). Must return an
        AuthResult, or raise AuthError on failure.
    """

    name: ClassVar[str] = "base"

    @abstractmethod
    async def initiate(self, request: Request) -> Response:
        ...

    @abstractmethod
    async def authenticate(self, request: Request) -> AuthResult:
        ...
