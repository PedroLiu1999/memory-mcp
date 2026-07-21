# memory-mcp

`memory-mcp` is a Model Context Protocol (MCP) server for persistent task management and agent memory, built with [FastMCP](https://github.com/jlowin/fastmcp) and [SQLAlchemy](https://www.sqlalchemy.org/).

It seamlessly supports **Neon Serverless Postgres** and **Neon Auth** for production/cloud deployments while retaining a **local SQLite** deployment with local JWT authentication.

---

## Key Features

- 🔒 **100% Strict Authentication**: Unauthenticated access is completely blocked in both local and cloud modes.
- ⚡ **Session-Aware MCP Tools**: Agents sign in **once** using `sign_in` or `register_account`. All subsequent tools (`create_task`, `write_memory`, `read_memory`) work naturally without passing token parameters.
- ✉️ **Account Registration & Neon Auth**: Supports registration (`register_account`), email verification (`verify_email`), and sign-in (`sign_in`).
- 👤 **Users Table & Data Isolation**: All tasks and memory entries are bound to registered user accounts in **Neon Postgres** (`users` table schema).
- 🔑 **Local Token Generator**: Includes a CLI tool (`scripts/generate_token.py`) to issue local JWT test tokens bound to verified emails.

---

## Directory Structure

```text
memory-mcp/
├── src/
│   └── memory_mcp/
│       ├── __init__.py      # Package exports
│       ├── server.py        # FastMCP server, auth tools, resources, and tool endpoints
│       ├── db.py            # DatabaseManager, UserModel, TaskModel, MemoryModel
│       ├── auth.py          # JWT verification, JWKS & Neon Auth API
│       ├── security.py      # SecurityContext task-isolated session resolution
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

### Installation

Clone the repository and install dependencies:

```bash
git clone https://github.com/PedroLiu1999/memory-mcp.git
cd memory-mcp
uv sync
```

---

## Authentication Workflow

### 1. Sign In Once

An agent signs in using `sign_in` or `register_account`:

```python
# Sign In
sign_in(email="agent@example.com", password="SecurePassword123!")

# Or Register New Account
register_account(email="agent@example.com", password="SecurePassword123!")
```

### 2. Use All Tools "As Is"

Once signed in, the active session is automatically cached for that process connection. The agent calls all tools naturally **without filling in any token or user_id parameters**:

```python
create_task(title="Build Search", description="Implement search feature")
write_memory(key="notes", content="Search index architecture details")
read_memory(key="notes")
```

---

## Testing in MCP Inspector

Launch MCP Inspector:

```bash
npx @modelcontextprotocol/inspector uv run memory-mcp
```

1. Select **`sign_in`** tool and enter your `email` and `password`. Click **Run Tool**.
2. Run any tool (e.g. `write_memory` or `create_task`) **without filling in any token or user_id fields**!

---

## MCP API Reference

### Auth Tools

- `sign_in(email, password)` — Sign in to an existing account and activate session.
- `register_account(email, password)` — Register a new user account.
- `verify_email(email, token)` — Verify email token received via inbox (Neon Auth).

### Resources

- `workspace://tasks/active` — List all active tasks for the authenticated session user.
- `workspace://memory/keys` — Index of all saved memory keys for the authenticated session user.

### Data Tools

- `create_task(title, description, parent_id=None)` — Create a task or sub-task.
- `update_task_status(task_id, status)` — Update task status (`todo`, `in_progress`, `blocked`, `done`).
- `write_memory(key, content)` — Store research or intermediate notes under a key.
- `read_memory(key)` — Retrieve stored context by key.

---

## Testing

Run the full integration test suite:

```bash
PYTHONPATH=. uv run python -m tests.test_integration
```

---

## License

MIT
