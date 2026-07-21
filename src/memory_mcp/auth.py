import re
import hmac
import hashlib
import secrets
import logging
from typing import Optional, Tuple

logger = logging.getLogger("memory-mcp.auth")

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PBKDF2_ITERATIONS = 100_000

def validate_email_format(email: str) -> bool:
    """Validates basic email syntax."""
    return bool(email and EMAIL_REGEX.match(email.strip()))

def hash_password(password: str, salt: Optional[str] = None) -> Tuple[str, str]:
    """
    Hashes a plain password using PBKDF2-HMAC-SHA256 with 100,000 iterations.
    Returns a tuple of (hash_hex, salt_hex).
    """
    if not password:
        raise ValueError("Password cannot be empty")

    if salt is None:
        salt_bytes = secrets.token_bytes(16)
        salt_hex = salt_bytes.hex()
    else:
        salt_bytes = bytes.fromhex(salt)
        salt_hex = salt

    derived = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt_bytes,
        PBKDF2_ITERATIONS
    )
    return derived.hex(), salt_hex

def verify_password(password: str, stored_hash: str, salt: str) -> bool:
    """
    Verifies a plain password against a stored PBKDF2 hash and salt.
    Uses constant-time comparison (hmac.compare_digest) to prevent timing attacks.
    """
    if not password or not stored_hash or not salt:
        return False
    try:
        computed_hash, _ = hash_password(password, salt=salt)
        return hmac.compare_digest(computed_hash, stored_hash)
    except Exception as e:
        logger.warning(f"Password verification error: {e}")
        return False
