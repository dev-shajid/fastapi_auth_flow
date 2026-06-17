from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from fastapi import Request as FastAPIRequest, Response as FastAPIResponse

from .core.auth_kit import AuthKit
from .core.http import Response as CoreResponse, RedirectResponse as CoreRedirectResponse, JSONResponse as CoreJSONResponse


class FastAPIAuthKit(AuthKit):
    """
    A FastAPI-compatible adapter for AuthKit.
    Automatically converts framework-agnostic core Response objects to native FastAPI Response objects.
    """

    async def initiate(self, name: str, request: Any) -> Any:
        core_response = await super().initiate(name, request)
        return self._to_fastapi_response(core_response)

    async def complete(self, name: str, request: Any) -> Any:
        core_response = await super().complete(name, request)
        return self._to_fastapi_response(core_response)

    def _to_fastapi_response(self, response: Any) -> Any:
        from fastapi import Response as FastAPIResponse
        from fastapi.responses import JSONResponse as FastAPIJSONResponse, RedirectResponse as FastAPIRedirectResponse

        if isinstance(response, FastAPIResponse):
            return response
        if isinstance(response, CoreRedirectResponse):
            return FastAPIRedirectResponse(
                url=response.url,
                status_code=response.status_code,
                headers=response.headers,
            )
        if isinstance(response, CoreJSONResponse):
            return FastAPIJSONResponse(
                content=response.content,
                status_code=response.status_code,
                headers=response.headers,
            )
        if isinstance(response, CoreResponse):
            return FastAPIResponse(
                content=response.content,
                status_code=response.status_code,
                headers=response.headers,
            )
        return response
