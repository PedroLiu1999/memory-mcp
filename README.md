# memory-mcp

`memory-mcp` is a Model Context Protocol (MCP) server for persistent task tracking and agent memory, built with [FastMCP](https://github.com/jlowin/fastmcp) and [SQLAlchemy](https://www.sqlalchemy.org/).

It provides **100% internal user authentication** with PBKDF2 password hashing stored directly in the database (`users` table) and in-memory session management. It works seamlessly with **Neon Serverless Postgres** or local **SQLite**.

---

## Key Features

- 🔒 **100% Internal Password Authentication**: PBKDF2-HMAC-SHA256 password hashing with 100,000 iterations and cryptographically random 16-byte salts (`hashlib` + `secrets`). Zero external auth service dependencies!
- ⚡ **Session-Aware MCP Tools**: Agents sign in **once** using `sign_in(email, password)` or `register_account(email, password)`. All subsequent tools (`create_task`, `write_memory`, `read_memory`) work naturally without needing token parameters.
- 👤 **Users Table & Tenant Isolation**: All tasks and memory entries are bound to registered user accounts in the database (`users` table schema).
- 🪶 **Zero Extra Dependencies**: Removed external JWT (`pyjwt`) and HTTP (`requests`) requirements.

---

## Directory Structure

```text
memory-mcp/
├── src/
│   └── memory_mcp/
│       ├── __init__.py      # Package exports
│       ├── server.py        # FastMCP server, auth tools, resources, and tool endpoints
│       ├── db.py            # DatabaseManager, UserModel, TaskModel, MemoryModel
│       ├── auth.py          # Internal PBKDF2 password hashing & email validation
│       ├── security.py      # SecurityContext task-isolated session resolution
│       └── repository.py    # UserRepository, TaskRepository, MemoryRepository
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

### 1. Register or Sign In

An agent registers or signs in using `register_account` or `sign_in`:

```python
# Register New Account
register_account(email="agent@example.com", password="SecurePassword123!")

# Or Sign In to Existing Account
sign_in(email="agent@example.com", password="SecurePassword123!")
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

1. Select **`register_account`** or **`sign_in`** tool and enter your `email` and `password`. Click **Run Tool**.
2. Run any tool (e.g. `write_memory` or `create_task`) **without filling in any token or user_id fields**!

---

## MCP API Reference

### Auth Tools

- `register_account(email, password)` — Register a new user account with PBKDF2 password hashing and activate session.
- `sign_in(email, password)` — Sign in to an existing account by verifying password hash and activate session.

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
