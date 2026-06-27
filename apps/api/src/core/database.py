import os
import sqlite3
import sys
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Any, Iterator, Sequence


API_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB = API_ROOT.parent / "web" / "data.db"
DB_PATH = Path(os.getenv("APP_DB_PATH", str(DEFAULT_DB))).resolve()
MIGRATIONS_DIR = API_ROOT.parent / "web" / "migrations"
_runtime_env: ContextVar[Any | None] = ContextVar("runtime_env", default=None)
_worker_env: Any | None = None


def set_runtime_env(env: Any | None):
    global _worker_env
    if env is not None:
        _worker_env = env
    return _runtime_env.set(env)


def reset_runtime_env(token) -> None:
    _runtime_env.reset(token)


def runtime_env() -> Any | None:
    env = _runtime_env.get() or _worker_env
    if env is None:
        return None
    if hasattr(env, "DB"):
        return env
    try:
        from workers._workers import _EnvWrapper

        return _EnvWrapper(env)
    except ImportError:
        return env


@contextmanager
def connection() -> Iterator[sqlite3.Connection]:
    db = sqlite3.connect(DB_PATH, timeout=20)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def initialize_database() -> None:
    if sys.platform == "emscripten":
        return
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with connection() as db:
        for migration in sorted(MIGRATIONS_DIR.glob("[0-9][0-9][0-9][0-9]_*.sql")):
            if int(migration.name.split("_", 1)[0]) >= 3:
                db.executescript(migration.read_text(encoding="utf-8"))


async def one(sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
    env = runtime_env()
    if env is not None and hasattr(env, "DB"):
        result = await env.DB.prepare(sql).bind(*params).first()
        return dict(result) if result else None
    with connection() as db:
        row = db.execute(sql, params).fetchone()
        return dict(row) if row else None


async def all_rows(sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    env = runtime_env()
    if env is not None and hasattr(env, "DB"):
        result = await env.DB.prepare(sql).bind(*params).all()
        return [dict(row) for row in (result.get("results", []) if result else [])]
    with connection() as db:
        return [dict(row) for row in db.execute(sql, params).fetchall()]


async def execute(sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any]:
    env = runtime_env()
    if env is not None and hasattr(env, "DB"):
        result = await env.DB.prepare(sql).bind(*params).run()
        return dict(result or {})
    with connection() as db:
        cursor = db.execute(sql, params)
        return {"changes": cursor.rowcount, "last_row_id": cursor.lastrowid}


async def execute_batch(statements: Sequence[tuple[str, tuple[Any, ...]]]) -> None:
    env = runtime_env()
    if env is not None and hasattr(env, "DB"):
        prepared = [env.DB.prepare(sql).bind(*params) for sql, params in statements]
        await env.DB.batch(prepared)
        return
    with connection() as db:
        for sql, params in statements:
            db.execute(sql, params)
