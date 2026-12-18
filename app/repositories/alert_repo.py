"""Alert storage. Dedupe keys prevent repeated alerts."""
from app.repositories.connection import cursor, fetch_all, fetch_one


def add(alert_type, dedupe_key, message, task_id=None, employee_id=None):
    with cursor() as cur:
        cur.execute(
            "INSERT IGNORE INTO alerts (alert_type, dedupe_key, task_id, employee_id, message)"
            " VALUES (%s,%s,%s,%s,%s)",
            (alert_type, dedupe_key, task_id, employee_id, message))
        return cur.rowcount


def unread():
    return fetch_all("SELECT * FROM alerts WHERE read_on IS NULL ORDER BY created_at DESC, id DESC")


def unread_count():
    return fetch_one("SELECT COUNT(*) AS n FROM alerts WHERE read_on IS NULL")["n"]


def mark_read(alert_id):
    with cursor() as cur:
        cur.execute("UPDATE alerts SET read_on=NOW() WHERE id=%s AND read_on IS NULL", (alert_id,))
