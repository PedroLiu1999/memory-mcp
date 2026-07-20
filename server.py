import sqlite3
import json
from typing import Optional
from fastmcp import FastMCP

# Initialize the FastMCP server
mcp = FastMCP("memory-mcp")
DB_PATH = "memory_mcp.db"

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

# --- Initialization ---
def init_db():
    with get_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT,
                status TEXT DEFAULT 'todo',
                parent_id INTEGER,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS memory (
                key TEXT PRIMARY KEY,
                content TEXT NOT NULL,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()

init_db()

# --- MCP Resources (The View) ---

@mcp.resource("workspace://tasks/active")
def active_tasks() -> str:
    """Returns a list of all tasks that are not yet done."""
    with get_db() as conn:
        tasks = conn.execute("SELECT id, title, status, parent_id FROM tasks WHERE status != 'done'").fetchall()
        if not tasks:
            return "No active tasks found."
        return json.dumps([dict(t) for t in tasks], indent=2)

@mcp.resource("workspace://memory/keys")
def memory_keys() -> str:
    """Returns an index of all available memory keys."""
    with get_db() as conn:
        keys = conn.execute("SELECT key, updated_at FROM memory").fetchall()
        if not keys:
            return "Memory is currently empty."
        return json.dumps([dict(k) for k in keys], indent=2)


# --- MCP Tools (The Controller) ---

@mcp.tool()
def create_task(title: str, description: str, parent_id: Optional[int] = None) -> str:
    """Create a new task to track work. Use parent_id to break down larger tasks into sub-tasks."""
    with get_db() as conn:
        if parent_id is not None:
            parent = conn.execute("SELECT id FROM tasks WHERE id = ?", (parent_id,)).fetchone()
            if not parent:
                return f"Error: Parent task ID {parent_id} does not exist. Please check workspace://tasks/active."
        
        cursor = conn.execute(
            "INSERT INTO tasks (title, description, parent_id) VALUES (?, ?, ?)",
            (title, description, parent_id)
        )
        conn.commit()
        return f"Success: Created task '{title}' with ID {cursor.lastrowid}."

@mcp.tool()
def update_task_status(task_id: int, status: str) -> str:
    """Update a task's status. Valid statuses: 'todo', 'in_progress', 'blocked', 'done'."""
    valid_statuses = ['todo', 'in_progress', 'blocked', 'done']
    if status not in valid_statuses:
        return f"Error: '{status}' is not valid. Use one of {valid_statuses}."

    with get_db() as conn:
        task = conn.execute("SELECT id FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not task:
            return f"Error: Task ID {task_id} not found."

        # Semantic Guardrail: Prevent closing tasks with open sub-tasks
        if status == 'done':
            open_subs = conn.execute(
                "SELECT id FROM tasks WHERE parent_id = ? AND status != 'done'", 
                (task_id,)
            ).fetchall()
            
            if open_subs:
                open_ids = [str(s['id']) for s in open_subs]
                return f"Error: Cannot mark task {task_id} as done. It has incomplete sub-tasks: {', '.join(open_ids)}. Complete them first."

        conn.execute("UPDATE tasks SET status = ? WHERE id = ?", (status, task_id))
        conn.commit()
        return f"Success: Task {task_id} marked as {status}."

@mcp.tool()
def write_memory(key: str, content: str) -> str:
    """Store research, notes, or intermediate data. Overwrites existing keys."""
    with get_db() as conn:
        conn.execute(
            "INSERT INTO memory (key, content) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET content=excluded.content, updated_at=CURRENT_TIMESTAMP",
            (key, content)
        )
        conn.commit()
        return f"Success: Memory saved under key '{key}'."

@mcp.tool()
def read_memory(key: str) -> str:
    """Retrieve stored context or notes by key."""
    with get_db() as conn:
        row = conn.execute("SELECT content FROM memory WHERE key = ?", (key,)).fetchone()
        if not row:
            return f"Error: Memory key '{key}' not found. Check workspace://memory/keys for valid keys."
        return row['content']


# --- MCP Prompts (The SOPs) ---

@mcp.prompt()
def start_shift() -> str:
    """Standard operating procedure for the agent to begin work."""
    return """You are an autonomous project manager. Your environment is managed via the AgentSpace tools. 

1. First, read `workspace://tasks/active` to understand your current state.
2. Identify the highest priority 'todo' task.
3. If you lack context, check `workspace://memory/keys` and use `read_memory`.
4. Begin executing the task. Use `write_memory` to store intermediate work so you don't lose it.
5. Use `update_task_status` when you finish a task or if you become blocked.
6. If a task is too large, use `create_task` to spawn sub-tasks."""

if __name__ == "__main__":
    mcp.run()