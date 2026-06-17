import pytest
from unittest.mock import AsyncMock, MagicMock
from fastapi import Request
from fastapi.responses import Response

from ..auth_pipeline import (
    AuthKit,
    AuthError,
    AuthResult,
    AuthUser,
    BaseStrategy,
    CredentialsStrategy,
)


def test_auth_user_dataclass():
    user = AuthUser(
        id="123", email="test@example.com", name="Test User", picture="pic_url", email_verified=True
    )
    assert user.id == "123"
    assert user.email == "test@example.com"
    assert user.name == "Test User"
    assert user.picture == "pic_url"
    assert user.email_verified is True

    d = user.to_dict()
    assert d["id"] == "123"
    assert d["email"] == "test@example.com"
    assert d["name"] == "Test User"
    assert d["picture"] == "pic_url"
    assert d["emailVerified"] is True  # camelCase key check


def test_auth_result_dataclass():
    user = AuthUser(id="123")
    result = AuthResult(provider="google", user=user, raw={"foo": "bar"})
    assert result.provider == "google"
    assert result.user == user
    assert result.raw == {"foo": "bar"}

    d = result.to_dict()
    assert d["provider"] == "google"
    assert d["user"] == user.to_dict()
    assert d["raw"] == {"foo": "bar"}


def test_credentials_password_helpers():
    pwd = "super_secret_password"
    hashed = CredentialsStrategy.hash_password(pwd, rounds=4)  # lower rounds for fast tests
    assert hashed != pwd
    assert CredentialsStrategy.verify_password(pwd, hashed) is True
    assert CredentialsStrategy.verify_password("wrong_password", hashed) is False


@pytest.mark.asyncio
async def test_auth_kit_initialization_and_strategy_routing():
    # Setup dummy strategy
    class MockStrategy(BaseStrategy):
        name = "mock"

        async def initiate(self, request: Request) -> Response:
            return Response("initiated")

        async def authenticate(self, request: Request) -> AuthResult:
            user = AuthUser(id="mock_id")
            return AuthResult(provider="mock", user=user)

    mock_strategy = MockStrategy()

    # Mock callbacks
    on_authenticate = AsyncMock(return_value=Response("authenticated"))
    on_error = AsyncMock(return_value=Response("error"))

    kit = AuthKit(
        strategies={"mock": mock_strategy},
        on_authenticate=on_authenticate,
        on_error=on_error,
    )

    # Verify initiate
    request = MagicMock(spec=Request)
    resp = await kit.initiate("mock", request)
    assert resp.body == b"initiated"

    # Verify complete
    resp = await kit.complete("mock", request)
    assert resp.body == b"authenticated"
    on_authenticate.assert_called_once()

    # Test unregistered strategy
    resp = await kit.initiate("unregistered", request)
    on_error.assert_called_once()
    err = on_error.call_args[0][0]
    assert isinstance(err, AuthError)
    assert err.code == "UNKNOWN_STRATEGY"
    assert err.status == 500


@pytest.mark.asyncio
async def test_auth_kit_error_handling():
    class FailureStrategy(BaseStrategy):
        name = "fail"

        async def initiate(self, request: Request) -> Response:
            raise ValueError("custom launch fail")

        async def authenticate(self, request: Request) -> AuthResult:
            raise AuthError("auth fail message", status=400, code="CUSTOM_FAIL")

    kit = AuthKit(
        strategies={"fail": FailureStrategy()},
        on_authenticate=AsyncMock(),
        on_error=AsyncMock(side_effect=lambda err, req: Response(err.message, status_code=err.status)),
    )

    request = MagicMock(spec=Request)

    # Test initiate failure (ValueError wrapped into AuthError 500)
    resp = await kit.initiate("fail", request)
    assert resp.status_code == 500
    assert resp.body == b"custom launch fail"

    # Test authenticate failure (AuthError forwarded directly with custom status/code)
    resp = await kit.complete("fail", request)
    assert resp.status_code == 400
    assert resp.body == b"auth fail message"
