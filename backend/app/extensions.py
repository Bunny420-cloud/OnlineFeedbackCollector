import os
import re
import sqlite3
import threading
import time
from collections import defaultdict, deque
from contextlib import contextmanager

try:
    import psycopg2
    from psycopg2.extras import RealDictCursor
except ImportError:
    psycopg2 = None
    RealDictCursor = None

from .config import resolve_sqlite_path


class DatabaseManager:
    """
    Unified relational database abstraction supporting SQLite (development/local)
    and PostgreSQL via DATABASE_URL (production/Render).
    """

    def __init__(self):
        self.database_url = ""
        self.sqlite_path = ""
        self.backend = "sqlite"

    def init_app(self, app):
        self.database_url = (app.config.get("DATABASE_URL") or "").strip()
        if self.database_url.startswith("postgresql://"):
            if psycopg2 is None:
                raise RuntimeError("psycopg2-binary is required when DATABASE_URL is PostgreSQL.")
            self.backend = "postgresql"
        else:
            self.backend = "sqlite"
            db_name = app.config.get("DATABASE_NAME", "database.db")
            self.sqlite_path = resolve_sqlite_path(db_name)

    def _adapt_sql(self, sql: str) -> str:
        if self.backend == "postgresql":
            return sql.replace("?", "%s")
        return sql

    @contextmanager
    def connection(self):
        if self.backend == "postgresql":
            conn = psycopg2.connect(self.database_url, cursor_factory=RealDictCursor)
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
        else:
            conn = sqlite3.connect(self.sqlite_path, timeout=15)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def execute(self, sql: str, params=()):
        with self.connection() as conn:
            cur = conn.cursor()
            cur.execute(self._adapt_sql(sql), tuple(params))
            return cur.rowcount

    def executescript(self, sql_script: str):
        with self.connection() as conn:
            if self.backend == "sqlite":
                conn.executescript(sql_script)
            else:
                cur = conn.cursor()
                cur.execute(sql_script)

    def fetchone(self, sql: str, params=()):
        with self.connection() as conn:
            cur = conn.cursor()
            cur.execute(self._adapt_sql(sql), tuple(params))
            row = cur.fetchone()
            return dict(row) if row is not None else None

    def fetchall(self, sql: str, params=()):
        with self.connection() as conn:
            cur = conn.cursor()
            cur.execute(self._adapt_sql(sql), tuple(params))
            rows = cur.fetchall()
            return [dict(r) for r in rows]

    def insert(self, sql: str, params=()):
        with self.connection() as conn:
            cur = conn.cursor()
            adapted = self._adapt_sql(sql).strip().rstrip(";")
            if self.backend == "postgresql" and not re.search(r"\bRETURNING\b", adapted, re.IGNORECASE):
                adapted = f"{adapted} RETURNING id"
            cur.execute(adapted, tuple(params))
            if self.backend == "postgresql":
                row = cur.fetchone()
                return row["id"] if row and "id" in row else None
            return cur.lastrowid


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter."""

    def __init__(self):
        self._buckets: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def is_allowed(self, scope: str, key: str, limit: int, window_seconds: int = 60) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - window_seconds
        bucket_key = (scope, key)
        with self._lock:
            q = self._buckets[bucket_key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= limit:
                retry_after = max(1, int(window_seconds - (now - q[0])))
                return False, retry_after
            q.append(now)
            return True, 0

    def reset(self):
        with self._lock:
            self._buckets.clear()


db = DatabaseManager()
rate_limiter = SlidingWindowRateLimiter()
