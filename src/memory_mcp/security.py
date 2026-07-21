import os
import logging
import contextvars
from dataclasses import dataclass
from typing import Optional
from fastmcp import Context
from . import auth

logger = logging.getLogger("memory-mcp.security")

# ContextVar for thread-safe and asyncio task-safe concurrent session context
_active_security_context_var: contextvars.ContextVar[Optional["SecurityContext"]] = contextvars.ContextVar(
    "active_security_context", default=None
)

def set_active_context(sc: "SecurityContext"):
    _active_security_context_var.set(sc)

def get_active_context() -> Optional["SecurityContext"]:
    return _active_security_context_var.get()

def clear_active_context():
    _active_security_context_var.set(None)

@dataclass(frozen=True)
class SecurityContext:
    """
    Security Context module.
    Encapsulates identity extraction, token verification, and task-isolated session state caching.
    """
    user_id: Optional[str]
    auth_mode: str  # "explicit", "neon_auth", "local_jwt", "session", or "unauthenticated"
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
            sc = cls(user_id=user_id, auth_mode="explicit", is_authenticated=True, email=email)
            set_active_context(sc)
            return sc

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
                    sc = cls(user_id=str(uid), auth_mode=auth_mode, is_authenticated=True, email=email)
                    set_active_context(sc)
                    return sc
            except Exception as e:
                logger.warning(f"Failed to authenticate token in SecurityContext: {e}")

        # Task/Thread-isolated Session Caching Fallback: check if active session exists
        active = get_active_context()
        if active and active.is_authenticated:
            return active

        # Unauthenticated
        return cls(user_id=None, auth_mode="unauthenticated", is_authenticated=False, email=None)
