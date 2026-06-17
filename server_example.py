"""
server_example.py — full working example: Google OAuth + Credentials,
both funneling into the same on_authenticate hook.

Run:
    uvicorn server_example:app --reload --port 8000
"""
from __future__ import annotations

import os
import time
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse, Response
from pydantic import BaseModel

from auth_kit import AuthError, AuthResult, CredentialsStrategy, GoogleStrategy
from auth_kit.fastapi import FastAPIAuthKit

REQUIRED_ENV = ["GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "JWT_SECRET"]
missing = [k for k in REQUIRED_ENV if not os.environ.get(k)]
if missing:
    raise SystemExit(f"Missing required env vars: {', '.join(missing)}")

JWT_SECRET = os.environ["JWT_SECRET"]
NEXT_CLIENT_URL = os.environ.get("NEXT_CLIENT_URL", "http://localhost:3000")

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=[NEXT_CLIENT_URL],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── fake "database" — swap for Postgres/Mongo/whatever in real use ───────────
users_by_email: dict[str, dict] = {}

# Seed one credentials user for testing: email "test@example.com" / password "password123"
users_by_email["test@example.com"] = {
    "id": "user_1",
    "email": "test@example.com",
    "name": "Test User",
    "password_hash": CredentialsStrategy.hash_password("password123"),
    "emailVerified": True,
}

# ── strategies ────────────────────────────────────────────────────────────

google = GoogleStrategy(
    client_id=os.environ["GOOGLE_CLIENT_ID"],
    client_secret=os.environ["GOOGLE_CLIENT_SECRET"],
    redirect_uri=os.environ.get("GOOGLE_REDIRECT_URI", "http://localhost:8000/auth/google/callback"),
)


async def verify_credentials(email: str, password: str, request: Request) -> dict | None:
    record = users_by_email.get(email)
    if not record:
        return None
    if not CredentialsStrategy.verify_password(password, record["password_hash"]):
        return None
    return record  # normalized into result.user by the strategy


credentials = CredentialsStrategy(verify=verify_credentials)


# ── the ONE place that decides what happens after ANY successful login ──────
# Both Google and credentials funnel through here with the exact same shape.
async def on_authenticate(result: AuthResult, request: Request) -> Response:
    user = result.user

    # Example: upsert into your "DB" so Google logins also become real users
    if user.email and user.email not in users_by_email:
        users_by_email[user.email] = {**user.to_dict(), "provider": result.provider}

    now = datetime.now(timezone.utc)
    access_token = jwt.encode(
        {
            "id": user.id,
            "email": user.email,
            "name": user.name,
            "provider": result.provider,
            "iat": now,
            "exp": now + timedelta(days=1),
        },
        JWT_SECRET,
        algorithm="HS256",
    )
    refresh_token = jwt.encode(
        {"id": user.id, "type": "refresh", "iat": now, "exp": now + timedelta(days=7)},
        JWT_SECRET,
        algorithm="HS256",
    )

    # OAuth strategies (Google) need a redirect back to the frontend.
    # Credentials (a plain POST) just wants JSON back.
    if result.provider == "google":
        redirect_url = (
            f"{NEXT_CLIENT_URL}/auth/callback"
            f"?token={access_token}&refreshToken={refresh_token}"
        )
        return RedirectResponse(redirect_url)

    return JSONResponse(
        {"token": access_token, "refreshToken": refresh_token, "user": user.to_dict()}
    )


async def on_error(err: AuthError, request: Request) -> Response:
    print(f"[auth:{err.code}] {err.message}")
    return JSONResponse(status_code=err.status, content={"error": err.message, "code": err.code})


auth_kit = FastAPIAuthKit(
    strategies={"google": google, "credentials": credentials},
    on_authenticate=on_authenticate,
    on_error=on_error,
)

# ── routes — notice how uniform these are ───────────────────────────────────


@app.get("/auth/google")
async def google_start(request: Request) -> Response:
    return await auth_kit.initiate("google", request)


@app.get("/auth/google/callback")
async def google_callback(request: Request) -> Response:
    return await auth_kit.complete("google", request)


@app.post("/auth/login")
async def login(request: Request) -> Response:
    return await auth_kit.complete("credentials", request)


# Signup is intentionally NOT abstracted — it's a write to your own schema.
# CredentialsStrategy.hash_password() just keeps the hashing logic consistent.
class SignupBody(BaseModel):
    email: str
    password: str
    name: str | None = None


@app.post("/auth/signup", status_code=201)
async def signup(body: SignupBody):
    if body.email in users_by_email:
        raise HTTPException(status_code=409, detail="User already exists")

    password_hash = CredentialsStrategy.hash_password(body.password)
    user = {
        "id": f"user_{int(time.time() * 1000)}",
        "email": body.email,
        "name": body.name,
        "password_hash": password_hash,
        "emailVerified": False,
    }
    users_by_email[body.email] = user

    return {"message": "User created", "user": {"id": user["id"], "email": body.email, "name": body.name}}


# ── token routes (unchanged regardless of how the user originally logged in) ─


@app.post("/auth/verify")
async def verify_token(request: Request):
    auth_header = request.headers.get("authorization", "")
    token = auth_header.split(" ")[1] if " " in auth_header else None
    if not token:
        return JSONResponse(status_code=401, content={"authenticated": False, "error": "No token provided"})

    try:
        decoded = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
        return {"authenticated": True, "user": decoded}
    except jwt.PyJWTError as err:
        return JSONResponse(status_code=401, content={"authenticated": False, "error": str(err)})


@app.get("/health")
async def health():
    return {"status": "OK"}
