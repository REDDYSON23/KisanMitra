import logging
import os
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import StaticPool

logger = logging.getLogger(__name__)
DEFAULT_DATABASE_URL = "sqlite:///./data/kisanmitra.db"


class Base(DeclarativeBase):
    pass


class Database:
    def __init__(self, url: str | None = None):
        self.url = url or os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL)
        parsed = make_url(self.url)
        connect_args = {"check_same_thread": False} if parsed.get_backend_name() == "sqlite" else {}
        poolclass = StaticPool if parsed.get_backend_name() == "sqlite" and parsed.database in {None, "", ":memory:"} else None
        options = {"connect_args": connect_args}
        if poolclass:
            options["poolclass"] = poolclass
        self.engine = create_engine(self.url, **options)
        self.sessions = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.initialized = False
        self.error: str | None = None

    def initialize(self) -> None:
        parsed = make_url(self.url)
        if parsed.get_backend_name() == "sqlite" and parsed.database not in {None, "", ":memory:"}:
            Path(parsed.database).parent.mkdir(parents=True, exist_ok=True)
        # Import model definitions before create_all so local development is ready on first boot.
        import app.models  # noqa: F401

        Base.metadata.create_all(self.engine)
        self.initialized = True
        self.error = None

    def check(self) -> tuple[bool, str | None]:
        try:
            with self.engine.connect() as connection:
                connection.execute(text("SELECT 1"))
            self.error = None
            return True, None
        except Exception as exc:
            logger.warning("Database health check failed (%s)", type(exc).__name__)
            self.error = "Database is unavailable; persistent storage is not active."
            return False, self.error

    def mark_unavailable(self, exc: Exception) -> None:
        logger.exception("Database initialization failed", exc_info=exc)
        self.initialized = False
        self.error = "Database is unavailable; persistent storage is not active."
