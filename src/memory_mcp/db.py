import os
import re
from typing import Optional, Generator
from contextlib import contextmanager
from sqlalchemy import (
    create_engine,
    Column,
    Integer,
    String,
    Text,
    Boolean,
    DateTime,
    ForeignKey,
    PrimaryKeyConstraint,
    func,
)
from sqlalchemy.orm import sessionmaker, declarative_base, Session

def load_env_file():
    """Helper to load .env.local or .env into os.environ if present."""
    for env_path in [".env.local", ".env"]:
        if os.path.exists(env_path):
            with open(env_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#"):
                        continue
                    match = re.match(r"^([^=]+)=(.*)$", line)
                    if match:
                        key = match.group(1).strip()
                        val = match.group(2).strip()
                        if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
                            val = val[1:-1]
                        os.environ.setdefault(key, val)

load_env_file()

Base = declarative_base()

class UserModel(Base):
    __tablename__ = "users"

    id = Column(String(255), primary_key=True)
    email = Column(String(255), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=True)
    salt = Column(String(255), nullable=True)
    created_at = Column(DateTime, server_default=func.now())

class TaskModel(Base):
    __tablename__ = "tasks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String(255), ForeignKey("users.id"), nullable=False, index=True)
    title = Column(Text, nullable=False)
    description = Column(Text, nullable=True)
    status = Column(String(50), nullable=False, default="todo")
    parent_id = Column(Integer, ForeignKey("tasks.id"), nullable=True)
    created_at = Column(DateTime, server_default=func.now())

class MemoryModel(Base):
    __tablename__ = "memory"

    user_id = Column(String(255), ForeignKey("users.id"), primary_key=True)
    key = Column(String(255), primary_key=True)
    content = Column(Text, nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        PrimaryKeyConstraint("user_id", "key"),
    )

class DatabaseManager:
    """
    Deep Database Manager module.
    Encapsulates engine creation, Neon serverless connection pooling, schema initialization,
    and automatic session transaction management (commit/rollback/close).
    """

    def __init__(self, db_url: Optional[str] = None):
        self.db_url = db_url or self._resolve_db_url()
        self.is_postgres = self.db_url.startswith("postgresql")

        engine_kwargs = {}
        if not self.is_postgres:
            engine_kwargs["connect_args"] = {"check_same_thread": False}
        else:
            # Serverless Postgres Pool Tuning:
            # - pool_recycle=300: Recycles idle connections every 5m (matches Neon compute suspend timeout)
            # - pool_pre_ping=True: Verifies liveness before query execution (prevents cold-start reset errors)
            # - pool_size=5, max_overflow=10: Optimal concurrency for serverless workers
            engine_kwargs["pool_pre_ping"] = True
            engine_kwargs["pool_recycle"] = 300
            engine_kwargs["pool_size"] = 5
            engine_kwargs["max_overflow"] = 10

        self.engine = create_engine(self.db_url, **engine_kwargs)
        self.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)

    @staticmethod
    def _resolve_db_url() -> str:
        url = os.getenv("DATABASE_URL", "").strip()
        if not url:
            return "sqlite:///memory_mcp.db"
        if url.startswith("postgres://"):
            url = "postgresql+psycopg://" + url[len("postgres://"):]
        elif url.startswith("postgresql://") and not url.startswith("postgresql+"):
            url = "postgresql+psycopg://" + url[len("postgresql://"):]
        return url

    def init_db(self):
        Base.metadata.create_all(bind=self.engine)
        try:
            from sqlalchemy import inspect, text
            inspector = inspect(self.engine)
            if "users" in inspector.get_table_names():
                cols = [c["name"] for c in inspector.get_columns("users")]
                with self.engine.connect() as conn:
                    with conn.begin():
                        if "password_hash" not in cols:
                            conn.execute(text("ALTER TABLE users ADD COLUMN password_hash VARCHAR(255)"))
                        if "salt" not in cols:
                            conn.execute(text("ALTER TABLE users ADD COLUMN salt VARCHAR(255)"))
                        if "email_verified" in cols:
                            conn.execute(text("ALTER TABLE users ALTER COLUMN email_verified DROP NOT NULL"))
        except Exception as e:
            logger.warning(f"Lightweight column migration notice: {e}")

    @contextmanager
    def session(self) -> Generator[Session, None, None]:
        sess = self.SessionLocal()
        try:
            yield sess
            sess.commit()
        except Exception:
            sess.rollback()
            raise
        finally:
            sess.close()

# Default singleton instance
db_manager = DatabaseManager()

def init_db(target_engine=None):
    if target_engine:
        Base.metadata.create_all(bind=target_engine)
    else:
        db_manager.init_db()

def get_db_session(target_engine=None):
    if target_engine:
        return sessionmaker(autocommit=False, autoflush=False, bind=target_engine)()
    return db_manager.SessionLocal()
