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
    Encapsulates identity extraction, token verification, and fallback logic
    behind a clean, immutable seam.
    """
    user_id: str
    auth_mode: str  # "explicit", "neon_auth", "local_jwt", or "default"
    is_authenticated: bool = False

    @classmethod
    def from_request(
        cls,
        user_id: Optional[str] = None,
        token: Optional[str] = None,
        ctx: Optional[Context] = None
    ) -> "SecurityContext":
        if user_id:
            return cls(user_id=user_id, auth_mode="explicit", is_authenticated=True)

        target_token = token

        if not target_token and ctx and hasattr(ctx, "request_context") and ctx.request_context:
            headers = getattr(ctx.request_context, "headers", {}) or {}
            target_token = headers.get("authorization") or headers.get("Authorization")

        if target_token:
            try:
                payload = auth.verify_jwt_token(target_token)
                uid = payload.get("user_id") or payload.get("sub") or payload.get("id")
                if uid:
                    auth_mode = "neon_auth" if os.getenv("NEON_AUTH_JWKS_URL") else "local_jwt"
                    return cls(user_id=str(uid), auth_mode=auth_mode, is_authenticated=True)
            except Exception as e:
                logger.warning(f"Failed to authenticate token in SecurityContext: {e}")
                if os.getenv("ENFORCE_AUTH", "false").lower() == "true":
                    raise PermissionError(f"Authentication failed: {e}")

        default_uid = os.getenv("DEFAULT_USER_ID", auth.DEFAULT_USER_ID)
        return cls(user_id=default_uid, auth_mode="default", is_authenticated=False)
