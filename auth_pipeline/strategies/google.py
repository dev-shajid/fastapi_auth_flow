"""
strategies/google.py — OAuth 2.0 via Google.

Usage:

    google = GoogleStrategy(
        client_id=os.environ["GOOGLE_CLIENT_ID"],
        client_secret=os.environ["GOOGLE_CLIENT_SECRET"],
        redirect_uri="http://localhost:8000/auth/google/callback",
    )
"""
from __future__ import annotations

from urllib.parse import urlencode

import httpx
from fastapi import Request
from fastapi.responses import RedirectResponse, Response

from ..core.base_strategy import BaseStrategy
from ..core.errors import AuthError
from ..core.result import AuthResult, AuthUser

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USER_URL = "https://www.googleapis.com/oauth2/v2/userinfo"
DEFAULT_SCOPES = ("email", "profile")


class GoogleStrategy(BaseStrategy):
    name = "google"

    def __init__(
        self,
        *,
        client_id: str,
        client_secret: str,
        redirect_uri: str,
        scopes: tuple[str, ...] = DEFAULT_SCOPES,
        access_type: str = "offline",
        prompt: str = "consent",
    ) -> None:
        missing = [
            n
            for n, v in (("client_id", client_id), ("client_secret", client_secret), ("redirect_uri", redirect_uri))
            if not v
        ]
        if missing:
            raise ValueError(f"GoogleStrategy: missing required config: {', '.join(missing)}")

        self.client_id = client_id
        self.client_secret = client_secret
        self.redirect_uri = redirect_uri
        self.scopes = scopes
        self.access_type = access_type
        self.prompt = prompt

    async def initiate(self, request: Request) -> Response:
        params = {
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "response_type": "code",
            "scope": " ".join(self.scopes),
            "access_type": self.access_type,
            "prompt": self.prompt,
        }
        return RedirectResponse(f"{GOOGLE_AUTH_URL}?{urlencode(params)}")

    async def authenticate(self, request: Request) -> AuthResult:
        code = request.query_params.get("code")
        if not code:
            raise AuthError("Google OAuth: no code in callback query", status=400, code="MISSING_CODE")

        tokens = await self._exchange_code(code)
        profile = await self._fetch_profile(tokens["access_token"])

        user = AuthUser(
            id=profile["id"],
            email=profile.get("email"),
            name=profile.get("name"),
            picture=profile.get("picture"),
            email_verified=profile.get("verified_email", False),
        )
        return AuthResult(provider=self.name, user=user, raw={"profile": profile, "tokens": tokens})

    async def _exchange_code(self, code: str) -> dict:
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    GOOGLE_TOKEN_URL,
                    json={
                        "client_id": self.client_id,
                        "client_secret": self.client_secret,
                        "redirect_uri": self.redirect_uri,
                        "grant_type": "authorization_code",
                        "code": code,
                    },
                )
                resp.raise_for_status()
                return resp.json()
        except httpx.HTTPError as error:
            raise self._wrap_google_error(error) from error

    async def _fetch_profile(self, access_token: str) -> dict:
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    GOOGLE_USER_URL,
                    headers={"Authorization": f"Bearer {access_token}"},
                )
                resp.raise_for_status()
                return resp.json()
        except httpx.HTTPError as error:
            raise self._wrap_google_error(error) from error

    def _wrap_google_error(self, error: httpx.HTTPError) -> AuthError:
        status = 500
        message = str(error)

        if isinstance(error, httpx.HTTPStatusError):
            status = error.response.status_code
            try:
                body = error.response.json()
                message = body.get("error_description") or body.get("error") or message
            except ValueError:
                pass  # response wasn't JSON; keep the default message

        return AuthError(message, status=status, code="GOOGLE_OAUTH_ERROR", cause=error)
