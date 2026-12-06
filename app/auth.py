"""
Minimal API-key authentication.

Why API keys instead of full JWT/OAuth here: this is a small service with
no end-user login flow (no "users" in the product sense) — just clients
calling the API. An API key passed via header is the standard, simplest
correct choice for that case. If this grew into a multi-tenant product
with user accounts, JWT/OAuth2 would replace this.

Usage: send header  `X-API-Key: <value>`  on every request.
The expected key is read from the API_KEY environment variable so it's
never hard-coded; a dev default is provided so the project still runs
out of the box, but you should override it in real deployments.
"""
import os
from fastapi import Security, HTTPException, status
from fastapi.security.api_key import APIKeyHeader

API_KEY = os.getenv("API_KEY", "dev-only-insecure-key")
API_KEY_NAME = "X-API-Key"

api_key_header = APIKeyHeader(name=API_KEY_NAME, auto_error=False)


def require_api_key(key: str = Security(api_key_header)) -> str:
    if key is None or key != API_KEY:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid API key. Send it in the 'X-API-Key' header.",
        )
    return key
