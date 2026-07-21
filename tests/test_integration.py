import os
import tempfile
from pathlib import Path
from memory_mcp.db import DatabaseManager
from memory_mcp.security import SecurityContext
from memory_mcp.repository import TaskRepository, MemoryRepository
from memory_mcp import server
from scripts.generate_token import create_local_token

def test_database_manager_and_repositories():
    with tempfile.TemporaryDirectory() as tmp_dir:
        db_file = Path(tmp_dir) / "test_deep.db"
        db_url = f"sqlite:///{db_file}"
        db = DatabaseManager(db_url=db_url)
        db.init_db()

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
    token = create_local_token("bob_user")
    sec_token = SecurityContext.from_request(token=token)
    assert sec_token.user_id == "bob_user"
    assert sec_token.is_authenticated is True

    sec_explicit = SecurityContext.from_request(user_id="charlie_user")
    assert sec_explicit.user_id == "charlie_user"
    assert sec_explicit.auth_mode == "explicit"

    sec_default = SecurityContext.from_request()
    assert sec_default.user_id == "default_user"
    assert sec_default.is_authenticated is False

    print("✔ SecurityContext Resolution Test Passed!")

def test_server_end_to_end_integration():
    with tempfile.TemporaryDirectory() as tmp_dir:
        db_file = Path(tmp_dir) / "test_server.db"
        test_db = DatabaseManager(db_url=f"sqlite:///{db_file}")
        test_db.init_db()

        # Patch global db_manager in server
        server.db_manager = test_db

        token_alice = create_local_token("user_alice")
        token_bob = create_local_token("user_bob")

        res_a = server.create_task(title="Alice Task 1", description="Alice work", token=token_alice)
        assert "Created task 'Alice Task 1'" in res_a
        assert "user_alice" in res_a

        res_b = server.create_task(title="Bob Task 1", description="Bob work", token=token_bob)
        assert "Created task 'Bob Task 1'" in res_b
        assert "user_bob" in res_b

        mem_a = server.write_memory(key="notes", content="Alice notes", token=token_alice)
        assert "Success" in mem_a

        read_b = server.read_memory(key="notes", token=token_bob)
        assert "Error: Memory key 'notes' not found" in read_b

        read_a = server.read_memory(key="notes", token=token_alice)
        assert read_a == "Alice notes"

        print("✔ Server End-to-End Integration Test Passed!")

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

    test_uid = "test_neon_user"
    mem_res = server.write_memory(key="neon_deep_test", content="Neon deep architecture test", user_id=test_uid)
    assert "Success" in mem_res

    read_res = server.read_memory(key="neon_deep_test", user_id=test_uid)
    assert read_res == "Neon deep architecture test"

    print("✔ Neon Postgres Connection & Deep Execution Test Passed!")

if __name__ == "__main__":
    test_database_manager_and_repositories()
    test_security_context()
    test_server_end_to_end_integration()
    test_neon_postgres_connection()
