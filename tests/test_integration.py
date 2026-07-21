import os
import tempfile
from pathlib import Path
from memory_mcp.db import DatabaseManager, UserModel
from memory_mcp.security import SecurityContext, clear_active_context, set_active_context
from memory_mcp.repository import TaskRepository, MemoryRepository, UserRepository
from memory_mcp.auth import hash_password, verify_password, validate_email_format
from memory_mcp import server

def test_password_hashing_engine():
    password = "MySecurePassword123!"
    hash_hex, salt_hex = hash_password(password)
    assert hash_hex is not None and len(hash_hex) == 64
    assert salt_hex is not None and len(salt_hex) == 32

    # Verification should succeed with correct password
    assert verify_password(password, hash_hex, salt_hex) is True

    # Verification should fail with wrong password
    assert verify_password("WrongPassword!", hash_hex, salt_hex) is False

    print("✔ Internal Password Hashing Engine Unit Test Passed!")

def test_strict_unauthenticated_rejection():
    clear_active_context()
    with tempfile.TemporaryDirectory() as tmp_dir:
        db_file = Path(tmp_dir) / "test_unauth.db"
        test_db = DatabaseManager(db_url=f"sqlite:///{db_file}")
        test_db.init_db()

        server.db_manager = test_db

        # Calling tools without active authenticated session MUST return authentication error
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

        # Test UserRepository with PBKDF2 hashing
        with db.session() as session:
            user_repo = UserRepository(session)
            u = user_repo.create_user(email="alice@example.com", password="AlicePassword123!")
            assert u.id == "alice@example.com"
            assert u.email == "alice@example.com"
            assert u.password_hash is not None

        # Test UserRepository authentication
        with db.session() as session:
            user_repo = UserRepository(session)
            authenticated_user = user_repo.authenticate_user(email="alice@example.com", password="AlicePassword123!")
            assert authenticated_user is not None
            assert authenticated_user.email == "alice@example.com"

            failed_user = user_repo.authenticate_user(email="alice@example.com", password="WrongPassword!")
            assert failed_user is None

        # Test TaskRepository direct API
        with db.session() as session:
            task_repo = TaskRepository(session, user_id="alice@example.com")
            parent = task_repo.create_task("Parent Task", "Parent Desc")
            parent_id = parent.id
            assert parent_id is not None
            assert parent.status == "todo"

            child = task_repo.create_task("Child Task", "Child Desc", parent_id=parent_id)
            child_id = child.id
            assert child.parent_id == parent_id

        # Test Semantic Guardrail: Attempting to mark parent as done with open child
        with db.session() as session:
            task_repo = TaskRepository(session, user_id="alice@example.com")
            caught = False
            try:
                task_repo.update_status(parent_id, "done")
            except RuntimeError as e:
                caught = True
                assert "Incomplete sub-tasks exist" in str(e)
            assert caught, "Expected RuntimeError when marking parent task as done with open sub-task"

        # Mark child as done, then mark parent as done
        with db.session() as session:
            task_repo = TaskRepository(session, user_id="alice@example.com")
            task_repo.update_status(child_id, "done")
            updated_parent = task_repo.update_status(parent_id, "done")
            assert updated_parent.status == "done"

        # Test MemoryRepository direct API
        with db.session() as session:
            mem_repo = MemoryRepository(session, user_id="alice@example.com")
            mem_repo.write("config", "value1")

        with db.session() as session:
            mem_repo = MemoryRepository(session, user_id="alice@example.com")
            record = mem_repo.read("config")
            assert record is not None
            assert record.content == "value1"

        print("✔ Deep Modules (DatabaseManager & Repositories) Unit Test Passed!")

def test_security_context():
    clear_active_context()
    sec_unauth = SecurityContext.from_request()
    assert sec_unauth.user_id is None
    assert sec_unauth.is_authenticated is False

    set_active_context(SecurityContext(user_id="bob@example.com", auth_mode="session", is_authenticated=True, email="bob@example.com"))
    sec_auth = SecurityContext.from_request()
    assert sec_auth.user_id == "bob@example.com"
    assert sec_auth.is_authenticated is True

    print("✔ SecurityContext Strict Resolution Test Passed!")

def test_account_registration_and_sign_in_tools():
    import time
    test_email = f"agent_{int(time.time())}@example.com"
    test_password = "SecurePassword123!"

    with tempfile.TemporaryDirectory() as tmp_dir:
        db_file = Path(tmp_dir) / "test_auth_tools.db"
        test_db = DatabaseManager(db_url=f"sqlite:///{db_file}")
        test_db.init_db()

        server.db_manager = test_db
        clear_active_context()

        # Register account with valid email & password
        reg_res = server.register_account(email=test_email, password=test_password)
        assert "Success: Account registered and session activated" in reg_res

        # Verify registration automatically activated session
        create_res = server.create_task(title="Authenticated Task", description="Secured work")
        assert "Success: Created task 'Authenticated Task'" in create_res

        # Duplicate registration attempt should return error
        dup_res = server.register_account(email=test_email, password="AnyPassword!")
        assert "already registered" in dup_res

        # Sign-in with wrong password should fail
        clear_active_context()
        fail_res = server.sign_in(email=test_email, password="WrongPassword!")
        assert "Invalid email or password" in fail_res

        # Sign-in with correct password should succeed and activate session
        signin_res = server.sign_in(email=test_email, password=test_password)
        assert "Success: Signed in as" in signin_res

        read_res = server.read_memory(key="non_existent_key")
        assert "not found" in read_res or "empty" in read_res.lower()

        print("✔ Account Registration & Sign-In Tools Test Passed!")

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

    with pg_db.session() as session:
        user_repo = UserRepository(session)
        user_repo.ensure_user_exists(user_id="test_internal_user", email="test_internal_user@example.com", password="Password123!")

    set_active_context(SecurityContext(user_id="test_internal_user@example.com", auth_mode="session", is_authenticated=True, email="test_internal_user@example.com"))

    mem_res = server.write_memory(key="internal_auth_test", content="Internal PBKDF2 auth test")
    assert "Success" in mem_res

    read_res = server.read_memory(key="internal_auth_test")
    assert read_res == "Internal PBKDF2 auth test"

    print("✔ Neon Postgres Strict Auth Execution Test Passed!")

if __name__ == "__main__":
    test_password_hashing_engine()
    test_strict_unauthenticated_rejection()
    test_database_manager_and_repositories()
    test_security_context()
    test_account_registration_and_sign_in_tools()
    test_neon_postgres_connection()
