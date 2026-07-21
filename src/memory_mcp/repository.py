import datetime
from typing import Optional, List
from sqlalchemy import select
from sqlalchemy.orm import Session
from memory_mcp.db import UserModel, TaskModel, MemoryModel
from memory_mcp.auth import hash_password, verify_password

class UserRepository:
    """
    Deep User Repository module.
    Manages internal user account persistence, PBKDF2 password hashing, and authentication.
    """
    def __init__(self, session: Session):
        self.session = session

    def create_user(self, email: str, password: str, user_id: Optional[str] = None) -> UserModel:
        uid = user_id or email
        pwd_hash, salt = hash_password(password)
        stmt = select(UserModel).where(UserModel.id == uid)
        user = self.session.scalar(stmt)
        if user:
            user.email = email
            user.password_hash = pwd_hash
            user.salt = salt
        else:
            user = UserModel(id=uid, email=email, password_hash=pwd_hash, salt=salt)
            self.session.add(user)
        self.session.flush()
        return user

    def authenticate_user(self, email: str, password: str) -> Optional[UserModel]:
        user = self.get_by_email(email)
        if not user or not user.password_hash or not user.salt:
            return None
        if verify_password(password, user.password_hash, user.salt):
            return user
        return None

    def get_by_email(self, email: str) -> Optional[UserModel]:
        stmt = select(UserModel).where(UserModel.email == email)
        return self.session.scalar(stmt)

    def get_by_id(self, user_id: str) -> Optional[UserModel]:
        stmt = select(UserModel).where(UserModel.id == user_id)
        return self.session.scalar(stmt)

    def ensure_user_exists(self, user_id: str, email: Optional[str] = None, password: Optional[str] = None) -> UserModel:
        user_email = email or (user_id if "@" in user_id else f"{user_id}@local")
        stmt = select(UserModel).where((UserModel.id == user_id) | (UserModel.email == user_email))
        user = self.session.scalar(stmt)
        if not user:
            pwd_hash, salt = hash_password(password or "default_pass_123")
            user = UserModel(id=user_id, email=user_email, password_hash=pwd_hash, salt=salt)
            self.session.add(user)
            self.session.flush()
        return user


class TaskRepository:
    """
    Deep Task Repository module.
    Hides ORM query generation, transaction requirements, and semantic domain guardrails
    behind a clean interface.
    """
    VALID_STATUSES = ['todo', 'in_progress', 'blocked', 'done']

    def __init__(self, session: Session, user_id: str, email: Optional[str] = None):
        self.session = session
        self.user_id = user_id
        # Ensure user account exists in users table
        user_repo = UserRepository(session)
        user_repo.ensure_user_exists(user_id=self.user_id, email=email)

    def create_task(self, title: str, description: str, parent_id: Optional[int] = None) -> TaskModel:
        if parent_id is not None:
            parent_stmt = select(TaskModel).where(
                TaskModel.id == parent_id,
                TaskModel.user_id == self.user_id
            )
            parent = self.session.scalar(parent_stmt)
            if not parent:
                raise ValueError(f"Parent task ID {parent_id} does not exist for user '{self.user_id}'")

        task = TaskModel(
            user_id=self.user_id,
            title=title,
            description=description,
            parent_id=parent_id,
            status="todo"
        )
        self.session.add(task)
        self.session.flush()
        return task

    def update_status(self, task_id: int, status: str) -> TaskModel:
        if status not in self.VALID_STATUSES:
            raise ValueError(f"'{status}' is not valid. Must be one of {self.VALID_STATUSES}")

        stmt = select(TaskModel).where(TaskModel.id == task_id, TaskModel.user_id == self.user_id)
        task = self.session.scalar(stmt)
        if not task:
            raise KeyError(f"Task ID {task_id} not found for user '{self.user_id}'")

        if status == 'done':
            open_sub_stmt = select(TaskModel).where(
                TaskModel.parent_id == task_id,
                TaskModel.user_id == self.user_id,
                TaskModel.status != 'done'
            )
            open_subs = self.session.scalars(open_sub_stmt).all()
            if open_subs:
                open_ids = [str(s.id) for s in open_subs]
                raise RuntimeError(
                    f"Cannot mark task {task_id} as done. Incomplete sub-tasks exist: {', '.join(open_ids)}"
                )

        task.status = status
        self.session.flush()
        return task

    def list_active(self) -> List[TaskModel]:
        stmt = select(TaskModel).where(
            TaskModel.user_id == self.user_id,
            TaskModel.status != 'done'
        )
        return list(self.session.scalars(stmt).all())


class MemoryRepository:
    """
    Deep Memory Repository module.
    Hides memory key-value upsert logic and date maintenance behind a simple interface.
    """
    def __init__(self, session: Session, user_id: str, email: Optional[str] = None):
        self.session = session
        self.user_id = user_id
        # Ensure user account exists in users table
        user_repo = UserRepository(session)
        user_repo.ensure_user_exists(user_id=self.user_id, email=email)

    def write(self, key: str, content: str) -> MemoryModel:
        stmt = select(MemoryModel).where(
            MemoryModel.user_id == self.user_id,
            MemoryModel.key == key
        )
        mem = self.session.scalar(stmt)
        if mem:
            mem.content = content
            mem.updated_at = datetime.datetime.now(datetime.timezone.utc)
        else:
            mem = MemoryModel(user_id=self.user_id, key=key, content=content)
            self.session.add(mem)
        return mem

    def read(self, key: str) -> Optional[MemoryModel]:
        stmt = select(MemoryModel).where(
            MemoryModel.user_id == self.user_id,
            MemoryModel.key == key
        )
        return self.session.scalar(stmt)

    def list_keys(self) -> List[MemoryModel]:
        stmt = select(MemoryModel).where(MemoryModel.user_id == self.user_id)
        return list(self.session.scalars(stmt).all())
