# memory-mcp

`memory-mcp` is a Model Context Protocol (MCP) server for persistent task management and agent memory, built with [FastMCP](https://github.com/jlowin/fastmcp) and [SQLAlchemy](https://www.sqlalchemy.org/).

It seamlessly supports **Neon Serverless Postgres** and **Neon Auth** for production/cloud deployments while retaining a **local SQLite** deployment with local JWT authentication.

---

## Key Features

- 🔒 **100% Strict Authentication**: Unauthenticated access is completely blocked in both local and cloud modes. Every request requires a valid JWT token.
- ✉️ **Account Registration & Email Verification**: Agents register via valid email addresses (`register_account`) and verify codes (`verify_email`) via **Neon Auth**.
- 👤 **Users Table & Data Isolation**: All tasks and memory entries are bound to registered user accounts (`users` table schema).
- ⚡ **Dual Database Engine**: Connects to **Neon Serverless Postgres** when `DATABASE_URL` is set, and defaults to **local SQLite** (`memory_mcp.db`) for offline development.
- 🛡️ **Semantic Task Guardrails**: Prevents marking parent tasks as `done` if incomplete sub-tasks exist.
- 🔑 **Local Token Generator**: Includes a CLI tool (`scripts/generate_token.py`) to issue local JWT test tokens bound to verified emails.

---

## Directory Structure

```text
memory-mcp/
├── src/
│   └── memory_mcp/
│       ├── __init__.py      # Package initialization & exports
│       ├── server.py        # FastMCP server, auth tools, resources, and tool endpoints
│       ├── db.py            # DatabaseManager, UserModel, TaskModel, MemoryModel
│       ├── auth.py          # JWT verification, JWKS & Neon Auth API
│       ├── security.py      # SecurityContext identity resolution & strict auth
│       └── repository.py    # UserRepository, TaskRepository, MemoryRepository
├── scripts/
│   └── generate_token.py    # CLI tool to generate local JWT test tokens
├── tests/
│   └── test_integration.py  # Integration test suite
├── .env.example             # Example environment variable template
├── pyproject.toml           # Python project configuration & dependencies
└── README.md                # Project documentation
```

---

## Getting Started

### Prerequisites

- Python `>=3.12`
- [uv](https://github.com/astral-sh/uv) (recommended) or `pip`

### Installation

Clone the repository and install dependencies:

```bash
git clone https://github.com/PedroLiu1999/memory-mcp.git
cd memory-mcp
uv sync
```

---

## Environment Variables

| Variable | Description | Example |
| :--- | :--- | :--- |
| `DATABASE_URL` | Neon Postgres URL (leave empty for local SQLite) | `postgresql+psycopg://user:pass@ep-xyz.neon.tech/neondb?sslmode=require` |
| `NEON_AUTH_JWKS_URL` | Neon Auth JWKS endpoint URL | `https://ep-xyz.neonauth.neon.tech/neondb/auth/.well-known/jwks.json` |
| `NEON_AUTH_BASE_URL` | Neon Auth Base URL for sign-up & email verification | `https://ep-xyz.neonauth.neon.tech/neondb/auth` |
| `LOCAL_JWT_SECRET` | Secret key used for signing & verifying local JWTs | `memory-mcp-local-secret-key-12345` |

---

## Authentication & Account Setup

All tools (except account registration tools) require a valid JWT token.

### 1. Account Registration & Email Verification (Cloud Mode)

Agents register using `register_account` and verify their email via Neon Auth:

```python
register_account(email="agent@example.com", password="SecurePassword123")
verify_email(email="agent@example.com", code="123456")
```

### 2. Local Mode Authentication

Generate a local test JWT bound to a verified email:

```bash
uv run python scripts/generate_token.py --email agent@example.com
```

Pass the returned token in the `Authorization: Bearer <token>` header or supply `token="<jwt>"` in tool calls.

---

## MCP API Reference

### Auth & Account Tools

- `register_account(email, password)` — Register a new account with a valid email.
- `verify_email(email, code)` — Verify email code and retrieve session JWT (Neon Auth).

### Resources (Requires Auth)

- `workspace://tasks/active` — List all non-completed tasks for the authenticated user.
- `workspace://memory/keys` — Index of all saved memory keys for the authenticated user.

### Data Tools (Requires Auth)

- `create_task(title, description, parent_id=None, token=None)` — Create a task or sub-task.
- `update_task_status(task_id, status, token=None)` — Update task status (`todo`, `in_progress`, `blocked`, `done`).
- `write_memory(key, content, token=None)` — Store research or intermediate notes under a key.
- `read_memory(key, token=None)` — Retrieve stored context by key.

---

## Testing

Run the full integration test suite (covers strict unauthenticated rejection, user table creation, repository guardrails, local JWT auth, and Neon Postgres/Auth connectivity):

```bash
PYTHONPATH=. uv run python -m tests.test_integration
```

---

## License

MIT
