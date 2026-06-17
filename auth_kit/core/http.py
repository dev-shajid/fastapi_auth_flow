from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class Request(Protocol):
    """
    Protocol representing a framework-agnostic HTTP request.
    Any object that implements `query_params` and `json()` matches this protocol.
    """

    @property
    def query_params(self) -> dict[str, str]:
        ...

    async def json(self) -> dict[str, Any]:
        ...


class SimpleRequest:
    """
    A simple concrete implementation of the Request protocol.
    Useful for manual construction or other framework integrations.
    """

    def __init__(
        self,
        query_params: dict[str, str] | None = None,
        body: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        method: str = "GET",
        raw_request: Any = None,
    ) -> None:
        self._query_params = query_params or {}
        self._body = body or {}
        self.headers = headers or {}
        self.method = method
        self.raw_request = raw_request

    @property
    def query_params(self) -> dict[str, str]:
        return self._query_params

    async def json(self) -> dict[str, Any]:
        return self._body


class Response:
    """A framework-agnostic HTTP response."""

    def __init__(
        self,
        content: Any = None,
        status_code: int = 200,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.content = content
        self.status_code = status_code
        self.headers = headers or {}


class RedirectResponse(Response):
    """A framework-agnostic HTTP redirect response."""

    def __init__(
        self,
        url: str,
        status_code: int = 307,
        headers: dict[str, str] | None = None,
    ) -> None:
        headers = headers or {}
        headers["location"] = url
        super().__init__(content=None, status_code=status_code, headers=headers)
        self.url = url


class JSONResponse(Response):
    """A framework-agnostic HTTP JSON response."""

    def __init__(
        self,
        content: Any,
        status_code: int = 200,
        headers: dict[str, str] | None = None,
    ) -> None:
        headers = headers or {}
        headers["content-type"] = "application/json"
        super().__init__(content=content, status_code=status_code, headers=headers)
