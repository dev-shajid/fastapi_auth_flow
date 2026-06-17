import pytest
from fastapi import Request as FastAPIRequest
from fastapi.responses import JSONResponse as FastAPIJSONResponse, RedirectResponse as FastAPIRedirectResponse

from auth_kit import AuthError, AuthResult, CredentialsStrategy, GoogleStrategy
from auth_kit.core import AuthKit
from auth_kit.core.http import SimpleRequest, Response, RedirectResponse, JSONResponse
from auth_kit.fastapi import FastAPIAuthKit


@pytest.mark.asyncio
async def test_framework_agnostic_credentials():
    # Simple verify fn
    async def verify(email, password, req):
        if email == "user@example.com" and password == "secret":
            return {"id": "123", "email": email, "name": "Agnostic User"}
        return None

    credentials = CredentialsStrategy(verify=verify)

    # Agnostic request
    req = SimpleRequest(
        body={"email": "user@example.com", "password": "secret"}
    )

    # Verify initiate (returns JSON 405 error)
    resp = await credentials.initiate(req)
    assert isinstance(resp, JSONResponse)
    assert resp.status_code == 405

    # Verify authenticate (returns AuthResult)
    result = await credentials.authenticate(req)
    assert isinstance(result, AuthResult)
    assert result.provider == "credentials"
    assert result.user.id == "123"
    assert result.user.email == "user@example.com"
    assert result.user.name == "Agnostic User"

    # Test failure case
    req_fail = SimpleRequest(
        body={"email": "user@example.com", "password": "wrong"}
    )
    with pytest.raises(AuthError) as exc_info:
        await credentials.authenticate(req_fail)
    assert exc_info.value.status == 401
    assert exc_info.value.code == "INVALID_CREDENTIALS"


@pytest.mark.asyncio
async def test_auth_kit_agnostic_flow():
    async def verify(email, password, req):
        return {"id": "123", "email": email}

    credentials = CredentialsStrategy(verify=verify)

    # Define on_authenticate returning an agnostic JSONResponse
    async def on_authenticate(result, req):
        return JSONResponse({"authenticated": True, "user_id": result.user.id})

    auth_kit = AuthKit(
        strategies={"credentials": credentials},
        on_authenticate=on_authenticate,
    )

    req = SimpleRequest(
        body={"email": "user@example.com", "password": "any"}
    )

    # Run complete
    resp = await auth_kit.complete("credentials", req)
    assert isinstance(resp, JSONResponse)
    assert resp.status_code == 200
    assert resp.content == {"authenticated": True, "user_id": "123"}


@pytest.mark.asyncio
async def test_fastapi_adapter_flow():
    async def verify(email, password, req):
        return {"id": "123", "email": email}

    credentials = CredentialsStrategy(verify=verify)

    # Use FastAPIAuthKit adapter
    # Custom on_authenticate returning a native FastAPI RedirectResponse
    async def on_authenticate(result, req):
        return FastAPIRedirectResponse(url="/dashboard")

    auth_kit = FastAPIAuthKit(
        strategies={"credentials": credentials},
        on_authenticate=on_authenticate,
    )

    # Mock Starlette/FastAPI request
    from starlette.requests import Request as StarletteRequest
    
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/login",
        "headers": [(b"content-type", b"application/json")],
    }
    async def receive():
        return {
            "type": "http.request",
            "body": b'{"email": "user@example.com", "password": "any"}',
            "more_body": False,
        }

    fastapi_req = StarletteRequest(scope, receive)

    # Run complete — should yield a native FastAPI RedirectResponse
    resp = await auth_kit.complete("credentials", fastapi_req)
    assert isinstance(resp, FastAPIRedirectResponse)
    assert resp.status_code == 307
    assert resp.headers["location"] == "/dashboard"


@pytest.mark.asyncio
async def test_fastapi_adapter_error_conversion():
    async def verify(email, password, req):
        return None

    credentials = CredentialsStrategy(verify=verify)

    # Default error handler returns core JSONResponse,
    # FastAPIAuthKit should convert it to FastAPIJSONResponse.
    async def on_authenticate(result, req):
        return JSONResponse({})

    auth_kit = FastAPIAuthKit(
        strategies={"credentials": credentials},
        on_authenticate=on_authenticate,
    )

    # Mock Starlette/FastAPI request
    from starlette.requests import Request as StarletteRequest
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/login",
        "headers": [(b"content-type", b"application/json")],
    }
    async def receive():
        return {
            "type": "http.request",
            "body": b'{"email": "user@example.com", "password": "any"}',
            "more_body": False,
        }

    fastapi_req = StarletteRequest(scope, receive)

    resp = await auth_kit.complete("credentials", fastapi_req)
    assert isinstance(resp, FastAPIJSONResponse)
    assert resp.status_code == 401
