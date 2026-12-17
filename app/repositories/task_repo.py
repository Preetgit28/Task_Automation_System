from mysql.connector import IntegrityError

from app.repositories.connection import DuplicateError, cursor, fetch_all, fetch_one

BASE = ("SELECT t.id, t.project_id, t.task_number, t.title, t.description, t.priority, t.start_date, t.due_date,"
        " t.estimated_hours, t.status, t.blocked_reason, t.completed_at,"
        " p.project_code, p.name AS project_name, p.status AS project_status"
        " FROM tasks t JOIN projects p ON p.id = t.project_id")
ORDER = " ORDER BY FIELD(t.priority,'SEV-3','High','Medium','Low'), t.due_date, t.id"


def list_tasks(project_id=None, status=None, priority=None, query=""):
    sql, params = BASE + " WHERE 1=1", []
    if project_id:
        sql += " AND t.project_id = %s"
        params.append(project_id)
    if status:
        sql += " AND t.status = %s"
        params.append(status)
    if priority:
        sql += " AND t.priority = %s"
        params.append(priority)
    if query:
        sql += " AND t.title LIKE %s"
        params.append(f"%{query}%")
    return fetch_all(sql + ORDER, tuple(params))


def get(task_id):
    return fetch_one(BASE + " WHERE t.id = %s", (task_id,))


def create_task(d):
    """Insert the task, its first due date and its first history row in one transaction."""
    for attempt in (1, 2):
        try:
            with cursor() as cur:
                cur.execute("SELECT COALESCE(MAX(task_number),0)+1 AS n FROM tasks WHERE project_id=%s FOR UPDATE",
                            (d["project_id"],))
                number = cur.fetchone()["n"]
                cur.execute(
                    "INSERT INTO tasks (project_id, task_number, title, description, priority, start_date, due_date, estimated_hours)"
                    " VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                    (d["project_id"], number, d["title"], d["description"], d["priority"],
                     d["start_date"], d["due_date"], d["estimated_hours"]))
                task_id = cur.lastrowid
                cur.execute("INSERT INTO task_due_dates (task_id, due_date, reason) VALUES (%s,%s,NULL)",
                            (task_id, d["due_date"]))
                cur.execute("INSERT INTO task_status_history (task_id, old_status, new_status, reason, source)"
                            " VALUES (%s,NULL,'Not Started','Task created','Admin')", (task_id,))
                return task_id
        except IntegrityError as exc:
            if exc.errno != 1062 or attempt == 2:
                raise DuplicateError(str(exc)) from exc


def update_task(task_id, d):
    with cursor() as cur:
        cur.execute("UPDATE tasks SET title=%s, description=%s, priority=%s, start_date=%s, estimated_hours=%s WHERE id=%s",
                    (d["title"], d["description"], d["priority"], d["start_date"], d["estimated_hours"], task_id))


def change_status(task_id, old, new, reason, source):
    with cursor() as cur:
        cur.execute("UPDATE tasks SET status=%s, blocked_reason=%s,"
                    " completed_at = CASE WHEN %s = 'Completed' THEN NOW() ELSE NULL END WHERE id=%s",
                    (new, reason if new == "Blocked" else None, new, task_id))
        cur.execute("INSERT INTO task_status_history (task_id, old_status, new_status, reason, source) VALUES (%s,%s,%s,%s,%s)",
                    (task_id, old, new, reason, source))


def change_due_date(task_id, new_due, reason):
    with cursor() as cur:
        cur.execute("UPDATE tasks SET due_date=%s WHERE id=%s", (new_due, task_id))
        cur.execute("INSERT INTO task_due_dates (task_id, due_date, reason) VALUES (%s,%s,%s)", (task_id, new_due, reason))


def due_dates(task_id):
    return fetch_all("SELECT due_date, changed_on, reason FROM task_due_dates WHERE task_id=%s ORDER BY id", (task_id,))


def history(task_id):
    return fetch_all("SELECT old_status, new_status, reason, source, changed_on FROM task_status_history"
                     " WHERE task_id=%s ORDER BY id", (task_id,))


def auto_start(today):
    """Not Started tasks whose start date has arrived become In Progress (active projects only)."""
    with cursor() as cur:
        cur.execute("SELECT t.id FROM tasks t JOIN projects p ON p.id = t.project_id"
                    " WHERE t.status='Not Started' AND t.start_date <= %s AND p.status='Active' FOR UPDATE", (today,))
        ids = [r["id"] for r in cur.fetchall()]
        for i in ids:
            cur.execute("UPDATE tasks SET status='In Progress' WHERE id=%s", (i,))
            cur.execute("INSERT INTO task_status_history (task_id, old_status, new_status, reason, source)"
                        " VALUES (%s,'Not Started','In Progress','Start date reached','System')", (i,))
        return len(ids)


def status_counts():
    return {r["status"]: r["n"] for r in fetch_all("SELECT status, COUNT(*) AS n FROM tasks GROUP BY status")}


def overdue_count(today):
    return fetch_one("SELECT COUNT(*) AS n FROM tasks WHERE status <> 'Completed' AND due_date < %s", (today,))["n"]
