import os
import tempfile
from pathlib import Path
from memory_mcp.db import DatabaseManager, UserModel
from memory_mcp.security import SecurityContext
from memory_mcp.repository import TaskRepository, MemoryRepository, UserRepository
from memory_mcp.auth import get_token_verifier, LocalSecretVerifier, NeonJwksVerifier
from memory_mcp import server
from scripts.generate_token import create_local_token

def test_token_verifier_strategy():
    token = create_local_token("verifier_test_user", email="verifier@example.com")
    verifier = get_token_verifier(token)
    assert isinstance(verifier, LocalSecretVerifier)

    payload = verifier.verify(token)
    assert payload["user_id"] == "verifier_test_user"
    assert payload["email"] == "verifier@example.com"

    # Test NeonJwksVerifier instantiation with custom URL
    jwks_verifier = NeonJwksVerifier("https://example.neonauth.tech/neondb/auth/.well-known/jwks.json")
    assert jwks_verifier.jwks_url == "https://example.neonauth.tech/neondb/auth/.well-known/jwks.json"

    print("✔ TokenVerifier Strategy & Adapters Unit Test Passed!")

def test_strict_unauthenticated_rejection():
    from memory_mcp.security import clear_active_context
    clear_active_context()
    with tempfile.TemporaryDirectory() as tmp_dir:
        db_file = Path(tmp_dir) / "test_unauth.db"
        test_db = DatabaseManager(db_url=f"sqlite:///{db_file}")
        test_db.init_db()

        # Patch server db_manager
        server.db_manager = test_db

        # Calling tools without token/user_id MUST return authentication error
        res_create = server.create_task(title="Unauth Task", description="Testing rejection")
        assert "Error: Authentication required" in res_create

        res_read = server.read_memory(key="notes")
        assert "Error: Authentication required" in res_read

        res_tasks = server.active_tasks()
        assert "Error: Authentication required" in res_tasks

        print("✔ Strict Unauthenticated Rejection Test Passed!")

def test_database_manager_and_repositories():
    with tempfile.TemporaryDirectory() as tmp_dir:
        db_file = Path(tmp_dir) / "test_deep.db"
        db_url = f"sqlite:///{db_file}"
        db = DatabaseManager(db_url=db_url)
        db.init_db()

        # Test UserRepository
        with db.session() as session:
            user_repo = UserRepository(session)
            u = user_repo.create_user(email="alice@example.com", user_id="alice", email_verified=True)
            assert u.id == "alice"
            assert u.email == "alice@example.com"

        # Test TaskRepository direct API
        with db.session() as session:
            task_repo = TaskRepository(session, user_id="alice")
            parent = task_repo.create_task("Parent Task", "Parent Desc")
            parent_id = parent.id
            assert parent_id is not None
            assert parent.status == "todo"

            child = task_repo.create_task("Child Task", "Child Desc", parent_id=parent_id)
            child_id = child.id
            assert child.parent_id == parent_id

        # Test Semantic Guardrail: Attempting to mark parent as done with open child
        with db.session() as session:
            task_repo = TaskRepository(session, user_id="alice")
            caught = False
            try:
                task_repo.update_status(parent_id, "done")
            except RuntimeError as e:
                caught = True
                assert "Incomplete sub-tasks exist" in str(e)
            assert caught, "Expected RuntimeError when marking parent task as done with open sub-task"

        # Mark child as done, then mark parent as done
        with db.session() as session:
            task_repo = TaskRepository(session, user_id="alice")
            task_repo.update_status(child_id, "done")
            updated_parent = task_repo.update_status(parent_id, "done")
            assert updated_parent.status == "done"

        # Test MemoryRepository direct API
        with db.session() as session:
            mem_repo = MemoryRepository(session, user_id="alice")
            mem_repo.write("config", "value1")

        with db.session() as session:
            mem_repo = MemoryRepository(session, user_id="alice")
            record = mem_repo.read("config")
            assert record is not None
            assert record.content == "value1"

        print("✔ Deep Modules (DatabaseManager & Repositories) Unit Test Passed!")

def test_security_context():
    from memory_mcp.security import clear_active_context
    token = create_local_token("bob_user", email="bob@example.com")
    sec_token = SecurityContext.from_request(token=token)
    assert sec_token.user_id == "bob_user"
    assert sec_token.email == "bob@example.com"
    assert sec_token.is_authenticated is True

    # Clear active session to test unauthenticated request resolution
    clear_active_context()
    sec_unauth = SecurityContext.from_request()
    assert sec_unauth.user_id is None
    assert sec_unauth.is_authenticated is False

    print("✔ SecurityContext Strict Resolution Test Passed!")

def test_account_registration_and_auth_tools():
    import time
    test_email = f"agent_{int(time.time())}@example.com"

    with tempfile.TemporaryDirectory() as tmp_dir:
        db_file = Path(tmp_dir) / "test_auth_tools.db"
        test_db = DatabaseManager(db_url=f"sqlite:///{db_file}")
        test_db.init_db()

        server.db_manager = test_db

        # Register account with valid email
        reg_res = server.register_account(email=test_email, password="SecurePassword123!")
        assert "success" in reg_res.lower() or "registered" in reg_res.lower() or "notice" in reg_res.lower()

        # Register account with invalid email format
        invalid_res = server.register_account(email="invalid-email-format", password="Pass")
        assert "Error: 'invalid-email-format' is not a valid email address" in invalid_res

        # Generate local token for test_email and set active context
        token_agent1 = create_local_token(test_email, email=test_email)
        SecurityContext.from_request(token=token_agent1)

        # Create task authenticated via active session
        create_res = server.create_task(title="Authenticated Task", description="Secured work")
        assert "Success: Created task 'Authenticated Task'" in create_res

        print("✔ Account Registration & Verification Tools Test Passed!")

def test_neon_postgres_connection():
    if not os.path.exists(".env.local"):
        print("Skipping Neon Postgres test: .env.local not found")
        return

    from memory_mcp.db import load_env_file, DatabaseManager
    load_env_file()
    pg_url = DatabaseManager._resolve_db_url()
    if "postgresql" not in pg_url:
        print("Skipping Neon Postgres test: DATABASE_URL is not postgresql")
        return

    pg_db = DatabaseManager(db_url=pg_url)
    pg_db.init_db()
    server.db_manager = pg_db

    token_test = create_local_token("test_neon_user", email="neon_user@example.com")
    SecurityContext.from_request(token=token_test)

    mem_res = server.write_memory(key="neon_strict_test", content="Neon strict auth test")
    assert "Success" in mem_res

    read_res = server.read_memory(key="neon_strict_test")
    assert read_res == "Neon strict auth test"

    print("✔ Neon Postgres Strict Auth Execution Test Passed!")

if __name__ == "__main__":
    test_token_verifier_strategy()
    test_strict_unauthenticated_rejection()
    test_database_manager_and_repositories()
    test_security_context()
    test_account_registration_and_auth_tools()
    test_neon_postgres_connection()
