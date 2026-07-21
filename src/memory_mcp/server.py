import json
import datetime
from typing import Optional
from fastmcp import FastMCP, Context
from memory_mcp.db import db_manager
from memory_mcp.security import SecurityContext, set_active_context, get_active_context
from memory_mcp.repository import TaskRepository, MemoryRepository, UserRepository
from memory_mcp import auth

# Initialize FastMCP server & DB schema
mcp = FastMCP("memory-mcp")
db_manager.init_db()

AUTH_REQUIRED_ERROR = "Error: Authentication required. Please call sign_in(email, password) or register_account(email, password) to activate your session."

# --- MCP Auth Tools (Account Registration & Sign-In) ---

@mcp.tool()
def register_account(email: str, password: str) -> str:
    """Register a new user account with a valid email and password. Automatically activates session upon success."""
    if not auth.validate_email_format(email):
        return f"Error: '{email}' is not a valid email address. Please supply a valid email format."

    try:
        with db_manager.session() as session:
            user_repo = UserRepository(session)
            existing = user_repo.get_by_email(email)
            if existing:
                return f"Error: Account '{email}' is already registered. Please call sign_in(email, password) to authenticate."

            user_repo.create_user(email=email, password=password)

        set_active_context(SecurityContext(user_id=email, auth_mode="session", is_authenticated=True, email=email))
        return f"Success: Account registered and session activated for '{email}'! You can now use all MCP tools as is."
    except Exception as e:
        return f"Error registering account: {e}"

@mcp.tool()
def sign_in(email: str, password: str) -> str:
    """Sign in to a registered account with email and password. Activates session for all subsequent tool calls."""
    if not auth.validate_email_format(email):
        return f"Error: '{email}' is not a valid email address."

    try:
        with db_manager.session() as session:
            user_repo = UserRepository(session)
            user = user_repo.authenticate_user(email=email, password=password)
            if not user:
                return "Error: Invalid email or password. Please check your credentials or call register_account(email, password)."

        set_active_context(SecurityContext(user_id=email, auth_mode="session", is_authenticated=True, email=email))
        return f"Success: Signed in as '{email}'! Session activated — you can now use all MCP tools as is."
    except Exception as e:
        return f"Error signing in: {e}"

# --- MCP Resources (The View) ---

@mcp.resource("workspace://tasks/active")
def active_tasks(ctx: Context = None) -> str:
    """Returns a list of all tasks for the authenticated user that are not yet done."""
    sec = SecurityContext.from_request(ctx=ctx)
    if not sec.is_authenticated or not sec.user_id:
        return AUTH_REQUIRED_ERROR

    with db_manager.session() as session:
        repo = TaskRepository(session, sec.user_id, email=sec.email)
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
    if not sec.is_authenticated or not sec.user_id:
        return AUTH_REQUIRED_ERROR

    with db_manager.session() as session:
        repo = MemoryRepository(session, sec.user_id, email=sec.email)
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
    ctx: Context = None
) -> str:
    """Create a new task to track work. Requires authentication."""
    sec = SecurityContext.from_request(ctx=ctx)
    if not sec.is_authenticated or not sec.user_id:
        return AUTH_REQUIRED_ERROR

    try:
        with db_manager.session() as session:
            repo = TaskRepository(session, sec.user_id, email=sec.email)
            task = repo.create_task(title=title, description=description, parent_id=parent_id)
            return f"Success: Created task '{task.title}' with ID {task.id} for user '{sec.user_id}'."
    except Exception as e:
        return f"Error creating task: {e}"

@mcp.tool()
def update_task_status(
    task_id: int,
    status: str,
    ctx: Context = None
) -> str:
    """Update a task's status. Requires authentication. Valid statuses: 'todo', 'in_progress', 'blocked', 'done'."""
    sec = SecurityContext.from_request(ctx=ctx)
    if not sec.is_authenticated or not sec.user_id:
        return AUTH_REQUIRED_ERROR

    try:
        with db_manager.session() as session:
            repo = TaskRepository(session, sec.user_id, email=sec.email)
            task = repo.update_status(task_id=task_id, status=status)
            return f"Success: Task {task.id} marked as {task.status} for user '{sec.user_id}'."
    except Exception as e:
        return f"Error updating task status: {e}"

@mcp.tool()
def write_memory(
    key: str,
    content: str,
    ctx: Context = None
) -> str:
    """Store research, notes, or intermediate data. Requires authentication."""
    sec = SecurityContext.from_request(ctx=ctx)
    if not sec.is_authenticated or not sec.user_id:
        return AUTH_REQUIRED_ERROR

    try:
        with db_manager.session() as session:
            repo = MemoryRepository(session, sec.user_id, email=sec.email)
            repo.write(key=key, content=content)
            return f"Success: Memory saved under key '{key}' for user '{sec.user_id}'."
    except Exception as e:
        return f"Error writing memory: {e}"

@mcp.tool()
def read_memory(
    key: str,
    ctx: Context = None
) -> str:
    """Retrieve stored context or notes by key for the user. Requires authentication."""
    sec = SecurityContext.from_request(ctx=ctx)
    if not sec.is_authenticated or not sec.user_id:
        return AUTH_REQUIRED_ERROR

    with db_manager.session() as session:
        repo = MemoryRepository(session, sec.user_id, email=sec.email)
        mem = repo.read(key=key)
        if not mem:
            return f"Error: Memory key '{key}' not found for user '{sec.user_id}'. Check workspace://memory/keys for valid keys."
        return mem.content

# --- MCP Prompts (The SOPs) ---

@mcp.prompt()
def start_shift() -> str:
    """Standard operating procedure for the agent to begin work."""
    return """You are an autonomous project manager. Your environment is managed via the AgentSpace tools. 

1. Authenticate once using `sign_in(email, password)` or `register_account(email, password)`.
2. Once signed in, use all tools directly (`create_task`, `write_memory`, `read_memory`) without passing token or user_id parameters.
3. Read `workspace://tasks/active` to understand your current state.
4. Identify the highest priority 'todo' task.
5. If you lack context, check `workspace://memory/keys` and use `read_memory`.
6. Begin executing the task. Use `write_memory` to store intermediate work so you don't lose it.
7. Use `update_task_status` when you finish a task or if you become blocked.
8. If a task is too large, use `create_task` to spawn sub-tasks."""

def main():
    mcp.run()

if __name__ == "__main__":
    main()
