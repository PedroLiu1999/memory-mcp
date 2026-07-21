import logging
from dataclasses import dataclass
from typing import Optional
from fastmcp import Context

logger = logging.getLogger("memory-mcp.security")

# Module-level active session context for process connection
_active_security_context: Optional["SecurityContext"] = None

def set_active_context(sc: "SecurityContext"):
    global _active_security_context
    _active_security_context = sc

def get_active_context() -> Optional["SecurityContext"]:
    return _active_security_context

def clear_active_context():
    global _active_security_context
    _active_security_context = None

@dataclass(frozen=True)
class SecurityContext:
    """
    Security Context module.
    Encapsulates internal user identity resolution and active session state management.
    """
    user_id: Optional[str]
    auth_mode: str  # "explicit", "session", or "unauthenticated"
    is_authenticated: bool = False
    email: Optional[str] = None

    @classmethod
    def from_request(
        cls,
        user_id: Optional[str] = None,
        ctx: Optional[Context] = None
    ) -> "SecurityContext":
        if user_id:
            email = user_id if "@" in str(user_id) else None
            sc = cls(user_id=user_id, auth_mode="explicit", is_authenticated=True, email=email)
            set_active_context(sc)
            return sc

        # Check if active authenticated session exists (from sign_in or register_account)
        active = get_active_context()
        if active and active.is_authenticated:
            return active

        # Unauthenticated
        return cls(user_id=None, auth_mode="unauthenticated", is_authenticated=False, email=None)
