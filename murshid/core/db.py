"""Read-only access to the registrar database."""
from __future__ import annotations

import sqlite3
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

from ..config import DB_PATH


def ensure_db(path: Path = DB_PATH) -> Path:
    path = Path(path)
    if not path.exists():
        from ..data.seed import build
        build(path, verbose=False)
    return path


def readonly_sqlite(path: Path = DB_PATH) -> sqlite3.Connection:
    """A plain sqlite3 connection opened read-only: nothing can change the records."""
    path = ensure_db(path)
    return sqlite3.connect(f"{_file_uri(path)}?mode=ro", uri=True, check_same_thread=False)


def connect(path: Path = DB_PATH) -> sqlite3.Connection:
    con = readonly_sqlite(path)
    con.row_factory = sqlite3.Row
    return con


@lru_cache(maxsize=4)
def shared_connection(path: str = str(DB_PATH)) -> sqlite3.Connection:
    return connect(Path(path))


def sqlalchemy_engine(path: Path = DB_PATH):
    """SQLAlchemy engine over the read-only connection (used by the LangChain SQL agent).
    A creator function avoids URL-encoding problems with spaces in Windows paths."""
    from sqlalchemy import create_engine
    return create_engine("sqlite://", creator=lambda: readonly_sqlite(path))


def sqlalchemy_uri(path: Path = DB_PATH) -> str:
    """Read-only SQLAlchemy URI, used by the LangChain SQL agent."""
    path = ensure_db(path)
    return f"sqlite:///{_file_uri(path)}?mode=ro&uri=true"


def _file_uri(path: Path) -> str:
    """SQLite file URI: file:///home/x/db on POSIX, file:///C:/Users/x/db on Windows.
    Spaces and other special characters are percent-encoded."""
    p = quote(Path(path).resolve().as_posix(), safe="/:")
    return "file://" + ("" if p.startswith("/") else "/") + p
