"""
auth_pipeline — a unified, strategy-based auth system for FastAPI.

    from auth_pipeline import AuthKit, GoogleStrategy, CredentialsStrategy, AuthError

See README.md for the full architecture and usage guide.
"""
from .core import AuthError, AuthKit, AuthResult, AuthUser, BaseStrategy
from .strategies import CredentialsStrategy, GoogleStrategy

__all__ = [
    "AuthKit",
    "BaseStrategy",
    "AuthError",
    "AuthResult",
    "AuthUser",
    "GoogleStrategy",
    "CredentialsStrategy",
]

__version__ = "1.0.0"