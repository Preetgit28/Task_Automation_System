"""Task assignments. Rows are ended (removed_on), never deleted."""
from app.repositories.connection import DuplicateError, cursor, fetch_all

INSERT = ("INSERT INTO task_assignments (task_id, employee_id, assigned_hours, assign_reason)"
          " VALUES (%s,%s,%s,%s)")
END = ("UPDATE task_assignments SET removed_on=NOW(), remove_reason=%s"
       " WHERE task_id=%s AND employee_id=%s AND removed_on IS NULL")


def for_task(task_id):
    """Current and past assignments of one task, oldest first."""
    return fetch_all(
        "SELECT a.id AS assignment_id, a.employee_id, a.assigned_on, a.assigned_hours,"
        " a.assign_reason, a.removed_on, a.remove_reason,"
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


def add(task_id, employee_ids, reason, hours_by_employee=None, schedule_by_employee=None):
    """Assign several employees in one transaction (all or none)."""
    from mysql.connector import IntegrityError
    try:
        with cursor() as cur:
            hours_by_employee = hours_by_employee or {}
            schedule_by_employee = schedule_by_employee or {}
            for employee_id in employee_ids:
                schedule = schedule_by_employee.get(employee_id)
                cur.execute(INSERT, (task_id, employee_id,
                                     None if schedule else hours_by_employee.get(employee_id), reason))
                assignment_id = cur.lastrowid
                for work_date, hours in (schedule or {}).items():
                    cur.execute(
                        "INSERT INTO task_assignment_hours (assignment_id, work_date, assigned_hours)"
                        " VALUES (%s,%s,%s)",
                        (assignment_id, work_date, hours))
    except IntegrityError as exc:
        if exc.errno == 1062:
            raise DuplicateError(str(exc)) from exc
        raise


def remove(task_id, employee_id, reason):
    with cursor() as cur:
        cur.execute(END, (reason, task_id, employee_id))


def set_hours(task_id, employee_id, hours):
    with cursor() as cur:
        cur.execute("UPDATE task_assignments SET assigned_hours=%s"
                    " WHERE task_id=%s AND employee_id=%s AND removed_on IS NULL",
                    (hours, task_id, employee_id))


def set_schedule(task_id, employee_id, schedule):
    """Replace a current assignment's date-by-date schedule."""
    with cursor() as cur:
        cur.execute("SELECT id FROM task_assignments"
                    " WHERE task_id=%s AND employee_id=%s AND removed_on IS NULL",
                    (task_id, employee_id))
        row = cur.fetchone()
        if row is None:
            return
        cur.execute("DELETE FROM task_assignment_hours WHERE assignment_id=%s", (row["id"],))
        cur.execute("UPDATE task_assignments SET assigned_hours=NULL"
                    " WHERE id=%s", (row["id"],))
        for work_date, hours in schedule.items():
            cur.execute(
                "INSERT INTO task_assignment_hours (assignment_id, work_date, assigned_hours)"
                " VALUES (%s,%s,%s)",
                (row["id"], work_date, hours))


def hours_for_range(start, end):
    """Current assignments whose task overlaps the requested date range."""
    return fetch_all(
        "SELECT a.employee_id, h.work_date, h.assigned_hours, t.id AS task_id,"
        " h.work_date AS start_date, h.work_date AS due_date"
        " FROM task_assignments a JOIN task_assignment_hours h ON h.assignment_id=a.id"
        " JOIN tasks t ON t.id=a.task_id JOIN projects p ON p.id=t.project_id"
        " WHERE a.removed_on IS NULL AND t.status NOT IN ('Blocked','Completed')"
        " AND p.status='Active' AND h.work_date BETWEEN %s AND %s"
        " UNION ALL "
        "SELECT a.employee_id, NULL AS work_date, a.assigned_hours, t.id AS task_id,"
        " t.start_date, CASE WHEN t.due_date<CURDATE() THEN CURDATE() ELSE t.due_date END AS due_date"
        " FROM task_assignments a JOIN tasks t ON t.id=a.task_id JOIN projects p ON p.id=t.project_id"
        " WHERE a.removed_on IS NULL AND a.assigned_hours IS NOT NULL"
        " AND NOT EXISTS (SELECT 1 FROM task_assignment_hours h WHERE h.assignment_id=a.id)"
        " AND t.status NOT IN ('Blocked','Completed') AND p.status='Active'"
        " AND t.start_date<=%s AND CASE WHEN t.due_date<CURDATE() THEN CURDATE() ELSE t.due_date END >=%s",
        (start, end, end, start))


def schedule_for_task(task_id):
    """Date-by-date schedule for each current assignment."""
    rows = fetch_all(
        "SELECT a.employee_id, h.work_date, h.assigned_hours"
        " FROM task_assignments a JOIN task_assignment_hours h ON h.assignment_id=a.id"
        " WHERE a.task_id=%s AND a.removed_on IS NULL ORDER BY h.work_date",
        (task_id,))
    out = {}
    for r in rows:
        out.setdefault(r["employee_id"], {})[r["work_date"]] = r["assigned_hours"]
    return out


def handover(employee_id, moves, reason):
    """Deactivate an employee and apply the chosen replacements together.
    moves: list of (task_id, replacement_id, replacement_already_assigned)."""
    with cursor() as cur:
        for task_id, new_id, already in moves:
            cur.execute(END, (reason, task_id, employee_id))
            if not already:
                cur.execute(INSERT, (task_id, new_id, 8, reason))
        cur.execute("UPDATE employees SET is_active=0 WHERE id=%s", (employee_id,))
