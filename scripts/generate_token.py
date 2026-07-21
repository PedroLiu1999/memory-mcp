import argparse
import datetime
import os
import jwt

DEFAULT_SECRET = os.getenv("LOCAL_JWT_SECRET", "memory-mcp-local-secret-key-12345")

def create_local_token(user_id: str, email: str = None, secret: str = DEFAULT_SECRET, expires_hours: int = 24) -> str:
    now = datetime.datetime.now(datetime.timezone.utc)
    user_email = email or (user_id if "@" in str(user_id) else f"{user_id}@local")
    payload = {
        "sub": user_id,
        "user_id": user_id,
        "email": user_email,
        "iat": now,
        "exp": now + datetime.timedelta(hours=expires_hours)
    }
    return jwt.encode(payload, secret, algorithm="HS256")

def main():
    parser = argparse.ArgumentParser(description="Generate a local JWT token for memory-mcp development testing.")
    parser.add_argument("--user-id", "-u", default="dev_user_1", help="User ID to embed in the token payload")
    parser.add_argument("--email", "-e", default=None, help="User email address")
    parser.add_argument("--secret", "-s", default=DEFAULT_SECRET, help="Secret key used for signing HS256 JWT")
    parser.add_argument("--hours", default=24, type=int, help="Token validity duration in hours")

    args = parser.parse_args()
    token = create_local_token(user_id=args.user_id, email=args.email, secret=args.secret, expires_hours=args.hours)

    print("\n--- Generated Local JWT Token ---")
    print(f"User ID: {args.user_id}")
    print(f"Email:   {args.email or f'{args.user_id}@local'}")
    print(f"Token:   {token}")
    print("\nUsage example with FastMCP / headers:")
    print(f"Authorization: Bearer {token}")
    print("----------------------------------\n")

if __name__ == "__main__":
    main()
