import os
import re
import logging
from abc import ABC, abstractmethod
from typing import Optional, Dict, Any
import requests
import jwt
from jwt import PyJWKClient

logger = logging.getLogger("memory-mcp.auth")

DEFAULT_LOCAL_SECRET = os.getenv("LOCAL_JWT_SECRET", "memory-mcp-local-secret-key-12345")
EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

def validate_email_format(email: str) -> bool:
    """Validates basic email syntax."""
    return bool(email and EMAIL_REGEX.match(email.strip()))

class BaseTokenVerifier(ABC):
    """Abstract interface for JWT token verifiers."""
    @abstractmethod
    def verify(self, token: str) -> Dict[str, Any]:
        pass

class NeonJwksVerifier(BaseTokenVerifier):
    """Token verifier adapter for Neon Auth JWKS (RS256, ES256, EdDSA)."""
    def __init__(self, jwks_url: Optional[str] = None):
        self.jwks_url = jwks_url or os.getenv("NEON_AUTH_JWKS_URL")
        self._client: Optional[PyJWKClient] = PyJWKClient(self.jwks_url) if self.jwks_url else None

    def verify(self, token: str) -> Dict[str, Any]:
        if not self._client:
            raise ValueError("NEON_AUTH_JWKS_URL is not configured")
        signing_key = self._client.get_signing_key_from_jwt(token)
        return jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256", "ES256", "EdDSA"],
            options={"verify_aud": False}
        )

class LocalSecretVerifier(BaseTokenVerifier):
    """Token verifier adapter for Local Secret JWTs (HS256)."""
    def __init__(self, secret: Optional[str] = None):
        self.secret = secret or os.getenv("LOCAL_JWT_SECRET", DEFAULT_LOCAL_SECRET)

    def verify(self, token: str) -> Dict[str, Any]:
        return jwt.decode(
            token,
            self.secret,
            algorithms=["HS256"],
            options={"verify_aud": False}
        )

def get_token_verifier(token: str) -> BaseTokenVerifier:
    """
    Factory method that inspects token header algorithm and environment
    to return the appropriate TokenVerifier adapter.
    """
    if not token:
        raise ValueError("No token provided")

    cleaned_token = token[7:].strip() if token.lower().startswith("bearer ") else token.strip()

    try:
        header = jwt.get_unverified_header(cleaned_token)
        alg = header.get("alg")
    except Exception:
        alg = None

    jwks_url = os.getenv("NEON_AUTH_JWKS_URL")
    if jwks_url and alg in ["RS256", "ES256", "EdDSA"]:
        return NeonJwksVerifier(jwks_url)

    return LocalSecretVerifier()

def verify_jwt_token(token: str) -> Dict[str, Any]:
    """
    Convenience function delegating to the appropriate TokenVerifier adapter.
    """
    if not token:
        raise ValueError("No token provided")
    cleaned_token = token[7:].strip() if token.lower().startswith("bearer ") else token.strip()
    verifier = get_token_verifier(cleaned_token)
    return verifier.verify(cleaned_token)

def get_user_id_from_token(token: Optional[str]) -> Optional[str]:
    """
    Extracts the user_id/email from a token or authorization header.
    Returns None if token is missing or invalid.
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
    """Calls Neon Auth endpoint to register a new user email."""
    if not validate_email_format(email):
        raise ValueError(f"Invalid email address syntax: '{email}'")

    base_url = os.getenv("NEON_AUTH_BASE_URL")
    if base_url:
        try:
            url = f"{base_url.rstrip('/')}/sign-up/email"
            origin = os.getenv("NEON_AUTH_ORIGIN", base_url.rstrip('/'))
            headers = {
                "Origin": origin,
                "Content-Type": "application/json"
            }
            resp = requests.post(url, json={"email": email, "password": password, "name": email}, headers=headers, timeout=10)
            if resp.status_code < 400:
                result = resp.json() if resp.text else {}
                result["status"] = "neon_auth"
                return result
            logger.warning(f"Neon Auth Sign-Up returned HTTP {resp.status_code}: {resp.text}")
            return {
                "status": "neon_auth_error",
                "message": f"Neon Auth error ({resp.status_code}): {resp.text}"
            }
        except Exception as e:
            logger.warning(f"Neon Auth Sign-Up request failed: {e}")
            return {
                "status": "neon_auth_error",
                "message": f"Neon Auth connection failed: {e}"
            }

    return {
        "status": "local_mode",
        "message": f"Account for '{email}' registered in local mode. Generate a local JWT to authenticate."
    }

def neon_auth_verify_email(email: str, code: str) -> Dict[str, Any]:
    """Calls Neon Auth endpoint to verify email code and retrieve session JWT."""
    if not validate_email_format(email):
        raise ValueError(f"Invalid email address syntax: '{email}'")

    base_url = os.getenv("NEON_AUTH_BASE_URL")
    if base_url:
        try:
            url = f"{base_url.rstrip('/')}/verify-email"
            origin = os.getenv("NEON_AUTH_ORIGIN", base_url.rstrip('/'))
            headers = {
                "Origin": origin,
                "Content-Type": "application/json"
            }
            # Neon Auth (Better Auth) expects HTTP GET with ?token=code query parameter
            resp = requests.get(url, params={"token": code}, headers=headers, timeout=10)
            if resp.status_code < 400:
                result = resp.json() if resp.text else {}
                result["status"] = "neon_auth"
                return result
            logger.warning(f"Neon Auth Verification returned HTTP {resp.status_code}: {resp.text}")
            return {
                "status": "neon_auth_error",
                "message": f"Neon Auth verification error ({resp.status_code}): {resp.text}"
            }
        except Exception as e:
            logger.warning(f"Neon Auth Verification request failed: {e}")
            return {
                "status": "neon_auth_error",
                "message": f"Neon Auth connection failed: {e}"
            }

    return {
        "status": "local_mode",
        "message": "Local mode does not require email code verification. Use generate_token.py to get your JWT."
    }

def neon_auth_sign_in(email: str, password: str) -> Dict[str, Any]:
    """Calls Neon Auth endpoint to sign in with email and password to retrieve a session JWT."""
    if not validate_email_format(email):
        raise ValueError(f"Invalid email address syntax: '{email}'")

    base_url = os.getenv("NEON_AUTH_BASE_URL")
    if base_url:
        try:
            url = f"{base_url.rstrip('/')}/sign-in/email"
            origin = os.getenv("NEON_AUTH_ORIGIN", base_url.rstrip('/'))
            headers = {
                "Origin": origin,
                "Content-Type": "application/json"
            }
            resp = requests.post(url, json={"email": email, "password": password}, headers=headers, timeout=10)
            if resp.status_code < 400:
                result = resp.json() if resp.text else {}
                result["status"] = "neon_auth"
                return result
            logger.warning(f"Neon Auth Sign-In returned HTTP {resp.status_code}: {resp.text}")
            return {
                "status": "neon_auth_error",
                "message": f"Neon Auth sign-in error ({resp.status_code}): {resp.text}"
            }
        except Exception as e:
            logger.warning(f"Neon Auth Sign-In request failed: {e}")
            return {
                "status": "neon_auth_error",
                "message": f"Neon Auth connection failed: {e}"
            }

    return {
        "status": "local_mode",
        "message": f"Account for '{email}' authenticated in local mode. Generate a local JWT to authenticate."
    }
