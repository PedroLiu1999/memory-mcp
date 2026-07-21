import os
import logging
from dataclasses import dataclass
from typing import Optional
from fastmcp import Context
from . import auth

logger = logging.getLogger("memory-mcp.security")

@dataclass(frozen=True)
class SecurityContext:
    """
    Security Context module.
    Encapsulates identity extraction, token verification, and strict unauthenticated handling.
    """
    user_id: Optional[str]
    auth_mode: str  # "explicit", "neon_auth", "local_jwt", or "unauthenticated"
    is_authenticated: bool = False
    email: Optional[str] = None

    @classmethod
    def from_request(
        cls,
        user_id: Optional[str] = None,
        token: Optional[str] = None,
        ctx: Optional[Context] = None
    ) -> "SecurityContext":
        if user_id:
            email = user_id if "@" in str(user_id) else None
            return cls(user_id=user_id, auth_mode="explicit", is_authenticated=True, email=email)

        target_token = token

        if not target_token and ctx and hasattr(ctx, "request_context") and ctx.request_context:
            headers = getattr(ctx.request_context, "headers", {}) or {}
            target_token = headers.get("authorization") or headers.get("Authorization")

        if target_token:
            try:
                cleaned_token = target_token[7:].strip() if target_token.lower().startswith("bearer ") else target_token.strip()
                verifier = auth.get_token_verifier(cleaned_token)
                payload = verifier.verify(cleaned_token)
                uid = payload.get("user_id") or payload.get("sub") or payload.get("id") or payload.get("email")
                email = payload.get("email") or (uid if uid and "@" in str(uid) else None)
                if uid:
                    auth_mode = "neon_auth" if isinstance(verifier, auth.NeonJwksVerifier) else "local_jwt"
                    return cls(user_id=str(uid), auth_mode=auth_mode, is_authenticated=True, email=email)
            except Exception as e:
                logger.warning(f"Failed to authenticate token in SecurityContext: {e}")

        # Unauthenticated: default fallback removed completely
        return cls(user_id=None, auth_mode="unauthenticated", is_authenticated=False, email=None)
