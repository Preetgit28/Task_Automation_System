"""Task assignments. Rows are ended (removed_on), never deleted."""
from app.repositories.connection import DuplicateError, cursor, fetch_all

INSERT = "INSERT INTO task_assignments (task_id, employee_id, assign_reason) VALUES (%s,%s,%s)"
END = ("UPDATE task_assignments SET removed_on=NOW(), remove_reason=%s"
       " WHERE task_id=%s AND employee_id=%s AND removed_on IS NULL")


def for_task(task_id):
    """Current and past assignments of one task, oldest first."""
    return fetch_all(
        "SELECT a.employee_id, a.assigned_on, a.assign_reason, a.removed_on, a.remove_reason,"
        " e.employee_code, e.full_name, e.is_active"
        " FROM task_assignments a JOIN employees e ON e.id = a.employee_id"
        " WHERE a.task_id=%s ORDER BY a.id", (task_id,))


def open_work():
    """Current assignments on unfinished tasks of Active projects."""
    return fetch_all(
        "SELECT a.employee_id, t.id AS task_id, t.task_number, t.title, t.priority, t.status,"
        " t.start_date, t.due_date, p.project_code"
        " FROM task_assignments a JOIN tasks t ON t.id = a.task_id JOIN projects p ON p.id = t.project_id"
        " WHERE a.removed_on IS NULL AND t.status <> 'Completed' AND p.status = 'Active'"
        " ORDER BY p.project_code, t.task_number")


def add(task_id, employee_ids, reason):
    """Assign several employees in one transaction (all or none)."""
    from mysql.connector import IntegrityError
    try:
        with cursor() as cur:
            for employee_id in employee_ids:
                cur.execute(INSERT, (task_id, employee_id, reason))
    except IntegrityError as exc:
        if exc.errno == 1062:
            raise DuplicateError(str(exc)) from exc
        raise


def remove(task_id, employee_id, reason):
    with cursor() as cur:
        cur.execute(END, (reason, task_id, employee_id))


def handover(employee_id, moves, reason):
    """Deactivate an employee and apply the chosen replacements together.
    moves: list of (task_id, replacement_id, replacement_already_assigned)."""
    with cursor() as cur:
        for task_id, new_id, already in moves:
            cur.execute(END, (reason, task_id, employee_id))
            if not already:
                cur.execute(INSERT, (task_id, new_id, reason))
        cur.execute("UPDATE employees SET is_active=0 WHERE id=%s", (employee_id,))
