import json
import datetime
from typing import Optional
from fastmcp import FastMCP, Context
from .db import db_manager
from .security import SecurityContext
from .repository import TaskRepository, MemoryRepository

# Initialize FastMCP server & DB schema
mcp = FastMCP("memory-mcp")
db_manager.init_db()

# --- MCP Resources (The View) ---

@mcp.resource("workspace://tasks/active")
def active_tasks(ctx: Context = None) -> str:
    """Returns a list of all tasks for the authenticated user that are not yet done."""
    sec = SecurityContext.from_request(ctx=ctx)
    with db_manager.session() as session:
        repo = TaskRepository(session, sec.user_id)
        tasks = repo.list_active()
        if not tasks:
            return "No active tasks found."
        
        result = [
            {
                "id": t.id,
                "title": t.title,
                "description": t.description,
                "status": t.status,
                "parent_id": t.parent_id,
                "created_at": t.created_at.isoformat() if isinstance(t.created_at, datetime.datetime) else str(t.created_at)
            }
            for t in tasks
        ]
        return json.dumps(result, indent=2)

@mcp.resource("workspace://memory/keys")
def memory_keys(ctx: Context = None) -> str:
    """Returns an index of all available memory keys for the authenticated user."""
    sec = SecurityContext.from_request(ctx=ctx)
    with db_manager.session() as session:
        repo = MemoryRepository(session, sec.user_id)
        keys = repo.list_keys()
        if not keys:
            return "Memory is currently empty."
        
        result = [
            {
                "key": k.key,
                "updated_at": k.updated_at.isoformat() if isinstance(k.updated_at, datetime.datetime) else str(k.updated_at)
            }
            for k in keys
        ]
        return json.dumps(result, indent=2)


# --- MCP Tools (The Controller) ---

@mcp.tool()
def create_task(
    title: str,
    description: str,
    parent_id: Optional[int] = None,
    user_id: Optional[str] = None,
    token: Optional[str] = None,
    ctx: Context = None
) -> str:
    """Create a new task to track work. Use parent_id to break down larger tasks into sub-tasks."""
    sec = SecurityContext.from_request(user_id=user_id, token=token, ctx=ctx)
    try:
        with db_manager.session() as session:
            repo = TaskRepository(session, sec.user_id)
            task = repo.create_task(title=title, description=description, parent_id=parent_id)
            return f"Success: Created task '{task.title}' with ID {task.id} for user '{sec.user_id}'."
    except Exception as e:
        return f"Error creating task: {e}"

@mcp.tool()
def update_task_status(
    task_id: int,
    status: str,
    user_id: Optional[str] = None,
    token: Optional[str] = None,
    ctx: Context = None
) -> str:
    """Update a task's status. Valid statuses: 'todo', 'in_progress', 'blocked', 'done'."""
    sec = SecurityContext.from_request(user_id=user_id, token=token, ctx=ctx)
    try:
        with db_manager.session() as session:
            repo = TaskRepository(session, sec.user_id)
            task = repo.update_status(task_id=task_id, status=status)
            return f"Success: Task {task.id} marked as {task.status} for user '{sec.user_id}'."
    except Exception as e:
        return f"Error updating task status: {e}"

@mcp.tool()
def write_memory(
    key: str,
    content: str,
    user_id: Optional[str] = None,
    token: Optional[str] = None,
    ctx: Context = None
) -> str:
    """Store research, notes, or intermediate data. Overwrites existing keys for the user."""
    sec = SecurityContext.from_request(user_id=user_id, token=token, ctx=ctx)
    try:
        with db_manager.session() as session:
            repo = MemoryRepository(session, sec.user_id)
            repo.write(key=key, content=content)
            return f"Success: Memory saved under key '{key}' for user '{sec.user_id}'."
    except Exception as e:
        return f"Error writing memory: {e}"

@mcp.tool()
def read_memory(
    key: str,
    user_id: Optional[str] = None,
    token: Optional[str] = None,
    ctx: Context = None
) -> str:
    """Retrieve stored context or notes by key for the user."""
    sec = SecurityContext.from_request(user_id=user_id, token=token, ctx=ctx)
    with db_manager.session() as session:
        repo = MemoryRepository(session, sec.user_id)
        mem = repo.read(key=key)
        if not mem:
            return f"Error: Memory key '{key}' not found for user '{sec.user_id}'. Check workspace://memory/keys for valid keys."
        return mem.content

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

def main():
    mcp.run()

if __name__ == "__main__":
    main()
