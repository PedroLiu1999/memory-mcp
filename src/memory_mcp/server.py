import json
import datetime
from typing import Optional
from fastmcp import FastMCP, Context
from .db import db_manager
from .security import SecurityContext, set_active_context, get_active_context
from .repository import TaskRepository, MemoryRepository, UserRepository
from . import auth

# Initialize FastMCP server & DB schema
mcp = FastMCP("memory-mcp")
db_manager.init_db()

AUTH_REQUIRED_ERROR = "Error: Authentication required. Please supply a valid JWT token."

# --- MCP Auth Tools (Account Registration & Sign-In) ---

@mcp.tool()
def register_account(email: str, password: str) -> str:
    """Register a new user account with a valid email. Automatically activates session upon success."""
    if not auth.validate_email_format(email):
        return f"Error: '{email}' is not a valid email address. Please supply a valid email format."

    try:
        res = auth.neon_auth_sign_up(email=email, password=password)
        if res.get("status") == "neon_auth_error":
            msg = res.get("message", "")
            if "USER_ALREADY_EXISTS" in msg:
                with db_manager.session() as session:
                    user_repo = UserRepository(session)
                    user_repo.ensure_user_exists(user_id=email, email=email, email_verified=True)
                # Activate session for existing user
                set_active_context(SecurityContext(user_id=email, auth_mode="session", is_authenticated=True, email=email))
                return f"Notice: Account '{email}' is registered. Session activated! You can now use all MCP tools as is."
            return f"Error: Account registration failed via Neon Auth. {msg}"

        # Extract user_id from Neon Auth response
        neon_user = res.get("user", {})
        user_id = neon_user.get("id") or email

        with db_manager.session() as session:
            user_repo = UserRepository(session)
            user_repo.create_user(email=email, user_id=email, email_verified=bool(neon_user.get("emailVerified")))

        # Activate active session context
        set_active_context(SecurityContext(user_id=email, auth_mode="session", is_authenticated=True, email=email))

        # Extract session token from Neon Auth sign-up response
        token = res.get("token") or res.get("session", {}).get("token")

        if res.get("status") == "local_mode":
            return f"Success: Local account for '{email}' registered and session activated! You can now use all MCP tools as is."
        if token:
            return f"Success: Account registered for '{email}' and session activated! You can now use all MCP tools as is. Session Token: {token}"
        return f"Success: Account registered for '{email}'. Email verification is enabled — check your email inbox for the verification token and call verify_email(email, token)."
    except Exception as e:
        return f"Error registering account: {e}"

@mcp.tool()
def verify_email(email: str, token: str) -> str:
    """Verify account email address with the verification token/code received via email (Neon Auth)."""
    if not auth.validate_email_format(email):
        return f"Error: '{email}' is not a valid email address."

    try:
        res = auth.neon_auth_verify_email(email=email, code=token)
        if res.get("status") == "neon_auth_error":
            return f"Error: Email verification failed via Neon Auth. {res.get('message')}"

        with db_manager.session() as session:
            user_repo = UserRepository(session)
            user_repo.mark_email_verified(email=email)

        # Activate active session context
        set_active_context(SecurityContext(user_id=email, auth_mode="session", is_authenticated=True, email=email))

        session_token = res.get("token") or res.get("session", {}).get("token")
        if session_token:
            return f"Success: Email '{email}' verified & session activated! Session Token: {session_token}"
        return f"Success: Email '{email}' verified & session activated! You can now use all MCP tools as is."
    except Exception as e:
        return f"Error verifying email: {e}"

@mcp.tool()
def sign_in(email: str, password: str) -> str:
    """Sign in to a registered account. Once signed in, you can use all MCP tools as is without token/user_id arguments."""
    if not auth.validate_email_format(email):
        return f"Error: '{email}' is not a valid email address."

    try:
        res = auth.neon_auth_sign_in(email=email, password=password)
        if res.get("status") == "neon_auth_error":
            return f"Error: Sign-in failed via Neon Auth. {res.get('message')}"

        # Ensure user exists in local DB
        with db_manager.session() as session:
            user_repo = UserRepository(session)
            user_repo.ensure_user_exists(user_id=email, email=email, email_verified=True)

        # Activate active session context
        set_active_context(SecurityContext(user_id=email, auth_mode="session", is_authenticated=True, email=email))

        token = res.get("token") or res.get("session", {}).get("token")

        if res.get("status") == "local_mode":
            return f"Success: Authenticated as '{email}' (local mode). Session activated! You can now use all MCP tools as is."
        if token:
            return f"Success: Signed in as '{email}'! Session activated — you can now use all MCP tools as is. Session Token: {token}"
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
    user_id: Optional[str] = None,
    token: Optional[str] = None,
    ctx: Context = None
) -> str:
    """Create a new task to track work. Requires authentication."""
    sec = SecurityContext.from_request(user_id=user_id, token=token, ctx=ctx)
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
    user_id: Optional[str] = None,
    token: Optional[str] = None,
    ctx: Context = None
) -> str:
    """Update a task's status. Requires authentication. Valid statuses: 'todo', 'in_progress', 'blocked', 'done'."""
    sec = SecurityContext.from_request(user_id=user_id, token=token, ctx=ctx)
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
    user_id: Optional[str] = None,
    token: Optional[str] = None,
    ctx: Context = None
) -> str:
    """Store research, notes, or intermediate data. Requires authentication."""
    sec = SecurityContext.from_request(user_id=user_id, token=token, ctx=ctx)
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
    user_id: Optional[str] = None,
    token: Optional[str] = None,
    ctx: Context = None
) -> str:
    """Retrieve stored context or notes by key for the user. Requires authentication."""
    sec = SecurityContext.from_request(user_id=user_id, token=token, ctx=ctx)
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
