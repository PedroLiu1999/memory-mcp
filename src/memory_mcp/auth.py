import os
import re
import logging
from typing import Optional, Dict, Any
import requests
import jwt
from jwt import PyJWKClient

logger = logging.getLogger("memory-mcp.auth")

DEFAULT_LOCAL_SECRET = os.getenv("LOCAL_JWT_SECRET", "memory-mcp-local-secret-key-12345")
EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

_jwks_client: Optional[PyJWKClient] = None

def validate_email_format(email: str) -> bool:
    """Validates basic email syntax."""
    return bool(email and EMAIL_REGEX.match(email.strip()))

def get_jwks_client() -> Optional[PyJWKClient]:
    global _jwks_client
    jwks_url = os.getenv("NEON_AUTH_JWKS_URL")
    if jwks_url and _jwks_client is None:
        _jwks_client = PyJWKClient(jwks_url)
    return _jwks_client

def verify_jwt_token(token: str) -> Dict[str, Any]:
    """
    Verifies a JWT token.
    1. If token is signed with RS256/ES256 and NEON_AUTH_JWKS_URL is set, fetches key from Neon Auth JWKS.
    2. Otherwise (e.g. HS256 local tokens), verifies using LOCAL_JWT_SECRET.
    """
    if not token:
        raise ValueError("No token provided")

    # Clean bearer prefix if passed in header format
    if token.lower().startswith("bearer "):
        token = token[7:].strip()

    try:
        unverified_header = jwt.get_unverified_header(token)
        alg = unverified_header.get("alg")
    except Exception:
        alg = None

    jwks_url = os.getenv("NEON_AUTH_JWKS_URL")
    if jwks_url and alg in ["RS256", "ES256", "EdDSA"]:
        try:
            client = get_jwks_client()
            if client:
                signing_key = client.get_signing_key_from_jwt(token)
                return jwt.decode(
                    token,
                    signing_key.key,
                    algorithms=["RS256", "ES256", "EdDSA"],
                    options={"verify_aud": False}
                )
        except Exception as e:
            logger.warning(f"JWKS verification error: {e}")
            raise ValueError(f"Invalid JWKS token: {e}")

    # Fallback to local secret verification for HS256 local tokens
    local_secret = os.getenv("LOCAL_JWT_SECRET", DEFAULT_LOCAL_SECRET)
    return jwt.decode(
        token,
        local_secret,
        algorithms=["HS256"],
        options={"verify_aud": False}
    )

def get_user_id_from_token(token: Optional[str]) -> Optional[str]:
    """
    Extracts the user_id/email from a token or authorization header.
    Returns None if token is missing or invalid. Unauthenticated fallback is removed.
    """
    if not token:
        return None

    try:
        payload = verify_jwt_token(token)
        user_id = payload.get("user_id") or payload.get("sub") or payload.get("id") or payload.get("email")
        if user_id:
            return str(user_id)
        return None
    except Exception as e:
        logger.warning(f"JWT verification failed: {e}")
        return None

def neon_auth_sign_up(email: str, password: str) -> Dict[str, Any]:
    """Calls Neon Auth endpoint to register a new user email, falling back gracefully to local mode."""
    if not validate_email_format(email):
        raise ValueError(f"Invalid email address syntax: '{email}'")

    base_url = os.getenv("NEON_AUTH_BASE_URL")
    if base_url:
        try:
            url = f"{base_url.rstrip('/')}/sign-up/email"
            resp = requests.post(url, json={"email": email, "password": password, "name": email}, timeout=5)
            if resp.status_code < 400:
                return resp.json()
            logger.warning(f"Neon Auth Sign-Up returned HTTP {resp.status_code}: {resp.text}")
        except Exception as e:
            logger.warning(f"Neon Auth Sign-Up request failed: {e}")

    return {
        "status": "local_mode",
        "message": f"Account for '{email}' registered in local mode. Generate a local JWT to authenticate."
    }

def neon_auth_verify_email(email: str, code: str) -> Dict[str, Any]:
    """Calls Neon Auth endpoint to verify email code and retrieve session JWT, falling back gracefully to local mode."""
    if not validate_email_format(email):
        raise ValueError(f"Invalid email address syntax: '{email}'")

    base_url = os.getenv("NEON_AUTH_BASE_URL")
    if base_url:
        try:
            url = f"{base_url.rstrip('/')}/verify-email"
            resp = requests.post(url, json={"email": email, "code": code}, timeout=5)
            if resp.status_code < 400:
                return resp.json()
            logger.warning(f"Neon Auth Verification returned HTTP {resp.status_code}: {resp.text}")
        except Exception as e:
            logger.warning(f"Neon Auth Verification request failed: {e}")

    return {
        "status": "local_mode",
        "message": "Local mode does not require email code verification. Use generate_token.py to get your JWT."
    }
