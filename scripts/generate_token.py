import argparse
import datetime
import os
import jwt

DEFAULT_SECRET = os.getenv("LOCAL_JWT_SECRET", "memory-mcp-local-secret-key-12345")

def create_local_token(user_id: str, secret: str = DEFAULT_SECRET, expires_hours: int = 24) -> str:
    now = datetime.datetime.now(datetime.timezone.utc)
    payload = {
        "sub": user_id,
        "user_id": user_id,
        "iat": now,
        "exp": now + datetime.timedelta(hours=expires_hours)
    }
    return jwt.encode(payload, secret, algorithm="HS256")

def main():
    parser = argparse.ArgumentParser(description="Generate a local JWT token for memory-mcp development testing.")
    parser.add_argument("--user-id", "-u", default="dev_user_1", help="User ID to embed in the token payload")
    parser.add_argument("--secret", "-s", default=DEFAULT_SECRET, help="Secret key used for signing HS256 JWT")
    parser.add_argument("--hours", default=24, type=int, help="Token validity duration in hours")

    args = parser.parse_args()
    token = create_local_token(user_id=args.user_id, secret=args.secret, expires_hours=args.hours)

    print("\n--- Generated Local JWT Token ---")
    print(f"User ID: {args.user_id}")
    print(f"Token:   {token}")
    print("\nUsage example with FastMCP / headers:")
    print(f"Authorization: Bearer {token}")
    print("----------------------------------\n")

if __name__ == "__main__":
    main()
