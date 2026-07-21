import os
import logging
from typing import Optional, Dict, Any
import jwt
from jwt import PyJWKClient

logger = logging.getLogger("memory-mcp.auth")

DEFAULT_LOCAL_SECRET = os.getenv("LOCAL_JWT_SECRET", "memory-mcp-local-secret-key-12345")
DEFAULT_USER_ID = os.getenv("DEFAULT_USER_ID", "default_user")

_jwks_client: Optional[PyJWKClient] = None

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

    # Fallback to local secret verification for HS256 local tokens
    local_secret = os.getenv("LOCAL_JWT_SECRET", DEFAULT_LOCAL_SECRET)
    return jwt.decode(
        token,
        local_secret,
        algorithms=["HS256"],
        options={"verify_aud": False}
    )

def get_user_id_from_token(token: Optional[str]) -> str:
    if not token:
        return DEFAULT_USER_ID

    try:
        payload = verify_jwt_token(token)
        user_id = payload.get("user_id") or payload.get("sub") or payload.get("id")
        if user_id:
            return str(user_id)
        return DEFAULT_USER_ID
    except Exception as e:
        logger.warning(f"JWT verification failed: {e}")
        if os.getenv("ENFORCE_AUTH", "false").lower() == "true":
            raise PermissionError(f"Invalid authentication token: {e}")
        return DEFAULT_USER_ID
