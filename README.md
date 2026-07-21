# memory-mcp

`memory-mcp` is a Model Context Protocol (MCP) server for persistent task management and agent memory, built with [FastMCP](https://github.com/jlowin/fastmcp) and [SQLAlchemy](https://www.sqlalchemy.org/).

It seamlessly supports **Neon Serverless Postgres** and **Neon Auth** for production/cloud deployments while retaining a zero-dependency **local SQLite** fallback with local JWT authentication.

---

## Features

- ⚡ **Dual Database Engine**: Runs on **Neon Serverless Postgres** when `DATABASE_URL` is set, and automatically falls back to **local SQLite** (`memory_mcp.db`) for offline development.
- 🔒 **Multi-Tenant User Isolation**: All tasks and memory entries are strictly scoped by `user_id`.
- 🔐 **Dual Auth Support**:
  - **Cloud Mode**: Verifies JWTs against **Neon Auth** JWKS (`NEON_AUTH_JWKS_URL`).
  - **Local Mode**: Verifies `HS256` JWTs using `LOCAL_JWT_SECRET`.
- 🛡️ **Semantic Task Guardrails**: Prevents marking parent tasks as `done` if incomplete sub-tasks exist.
- 🔑 **Token Generator Utility**: Includes a CLI tool (`scripts/generate_token.py`) to easily issue local JWT test tokens.

---

## Directory Structure

```text
memory-mcp/
├── src/
│   └── memory_mcp/
│       ├── __init__.py      # Package initialization & exports
│       ├── server.py        # FastMCP server, resources, and tool endpoints
│       ├── db.py            # DatabaseManager & ORM models
│       ├── auth.py          # JWT verification & JWKS
│       ├── security.py      # SecurityContext identity resolution
│       └── repository.py    # Task & Memory Repositories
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

## Configuration

Copy `.env.example` to create your local environment file:

```bash
cp .env.example .env.local
```

### Environment Variables

| Variable | Description | Default / Example |
| :--- | :--- | :--- |
| `DATABASE_URL` | Neon Postgres URL (leave empty for local SQLite) | `postgresql+psycopg://user:pass@ep-xyz.neon.tech/neondb?sslmode=require` |
| `NEON_AUTH_JWKS_URL` | Neon Auth JWKS endpoint URL | `https://ep-xyz.neonauth.neon.tech/neondb/auth/.well-known/jwks.json` |
| `LOCAL_JWT_SECRET` | Secret key used for signing & verifying local JWTs | `memory-mcp-local-secret-key-12345` |
| `DEFAULT_USER_ID` | Default user ID when no token is provided | `default_user` |

---

## Deployment Options

### Option A: Local Deployment (SQLite)

Run the server without setting `DATABASE_URL`. It will automatically initialize and store data in `memory_mcp.db`.

1. Generate a local test token:
   ```bash
   uv run python scripts/generate_token.py --user-id alice
   ```
2. Start the MCP server:
   ```bash
   uv run memory-mcp
   # or: uv run python -m memory_mcp.server
   ```

### Option B: Cloud Deployment (Neon Postgres & Auth)

Link your Neon project using the Neon CLI:

```bash
npx -y neon env pull
```

This populates `DATABASE_URL` and `NEON_AUTH_JWKS_URL` in `.env.local`. Then start the server:

```bash
uv run memory-mcp
```

---

## MCP API Reference

### Resources

- `workspace://tasks/active` — List all non-completed tasks for the authenticated user.
- `workspace://memory/keys` — Index of all saved memory keys for the authenticated user.

### Tools

- `create_task(title, description, parent_id=None, token=None)` — Create a task or sub-task.
- `update_task_status(task_id, status, token=None)` — Update task status (`todo`, `in_progress`, `blocked`, `done`).
- `write_memory(key, content, token=None)` — Store research or intermediate notes under a key.
- `read_memory(key, token=None)` — Retrieve stored context by key.

### Prompts

- `start_shift` — Standard operating procedure for autonomous project management agents.

---

## Testing

Run the full integration test suite:

```bash
PYTHONPATH=. uv run python -m tests.test_integration
```

---

## License

MIT
