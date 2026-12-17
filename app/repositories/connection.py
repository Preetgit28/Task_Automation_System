"""MySQL connection pool and basic query helpers. Only repositories use these."""
from contextlib import contextmanager

from flask import current_app
from mysql.connector import pooling

_pool = None


class DuplicateError(Exception):
    """Raised when a unique value (for example employee ID or email) already exists."""


def _get_pool():
    global _pool
    if _pool is None:
        c = current_app.config
        _pool = pooling.MySQLConnectionPool(
            pool_name="app_pool", pool_size=c["DB_POOL_SIZE"], host=c["DB_HOST"],
            port=c["DB_PORT"], user=c["DB_USER"], password=c["DB_PASSWORD"],
            database=c["DB_NAME"], time_zone=c["DB_TIME_ZONE"], autocommit=False,
        )
    return _pool


def reset_pool():
    global _pool
    _pool = None


@contextmanager
def cursor():
    """Commit if the block succeeds, roll back if it fails."""
    conn = _get_pool().get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        yield cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def fetch_all(sql, params=()):
    with cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def fetch_one(sql, params=()):
    rows = fetch_all(sql, params)
    return rows[0] if rows else None


def execute(sql, params=()):
    """Run an INSERT/UPDATE. Returns (last_insert_id, rows_changed)."""
    from mysql.connector import IntegrityError
    try:
        with cursor() as cur:
            cur.execute(sql, params)
            return cur.lastrowid, cur.rowcount
    except IntegrityError as exc:
        if exc.errno == 1062:
            raise DuplicateError(str(exc)) from exc
        raise
