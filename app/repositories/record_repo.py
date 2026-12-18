"""Leave, comp-off, support duty, night duty and rest records. Column names come from fixed lists below."""
from app.repositories.connection import cursor, execute, fetch_all, fetch_one

TABLES = {"leave": "leave_records", "comp_off": "comp_off_records", "support": "support_duties", "night": "night_duties"}
DATE_COL = {"leave": "leave_date", "comp_off": "worked_date", "support": "duty_date", "night": "duty_date"}
COLUMNS = {
    "leave": ("leave_date", "leave_type", "reason"),
    "comp_off": ("worked_date", "duration", "expiry_date", "taken_on", "taken_part"),
    "support": ("duty_date", "start_time", "end_time", "notes"),
    "night": ("duty_date", "start_time", "end_time", "hours", "notes"),
}


def list_for_employee(kind, employee_id):
    return fetch_all(f"SELECT * FROM {TABLES[kind]} WHERE employee_id=%s ORDER BY {DATE_COL[kind]} DESC, id DESC", (employee_id,))


def get(kind, record_id):
    return fetch_one(f"SELECT * FROM {TABLES[kind]} WHERE id=%s", (record_id,))


def create(kind, employee_id, d):
    cols = COLUMNS[kind]
    sql = f"INSERT INTO {TABLES[kind]} (employee_id, {', '.join(cols)}) VALUES (%s, {', '.join(['%s'] * len(cols))})"
    return execute(sql, (employee_id, *[d[c] for c in cols]))[0]


def update(kind, record_id, d):
    cols = COLUMNS[kind]
    sql = f"UPDATE {TABLES[kind]} SET {', '.join(c + '=%s' for c in cols)} WHERE id=%s"
    execute(sql, (*[d[c] for c in cols], record_id))


def cancel(kind, record_id):
    if kind == "night":
        return cancel_night(record_id)
    execute(f"UPDATE {TABLES[kind]} SET status='Cancelled' WHERE id=%s", (record_id,))


def _insert_rests(cur, night_id, employee_id, rests):
    for r in rests:
        cur.execute("INSERT INTO rest_adjustments (night_duty_id, employee_id, rest_date, rest_hours, original_rest_date, is_full_day)"
                    " VALUES (%s,%s,%s,%s,%s,%s)",
                    (night_id, employee_id, r["rest_date"], r["rest_hours"], r["original_rest_date"], r["is_full_day"]))


def create_night(employee_id, d, rests):
    with cursor() as cur:
        cols = COLUMNS["night"]
        cur.execute(f"INSERT INTO night_duties (employee_id, {', '.join(cols)}) VALUES (%s, {', '.join(['%s'] * len(cols))})",
                    (employee_id, *[d[c] for c in cols]))
        night_id = cur.lastrowid
        _insert_rests(cur, night_id, employee_id, rests)
        return night_id


def update_night(night_id, employee_id, d, rests):
    with cursor() as cur:
        cols = COLUMNS["night"]
        cur.execute(f"UPDATE night_duties SET {', '.join(c + '=%s' for c in cols)} WHERE id=%s", (*[d[c] for c in cols], night_id))
        cur.execute("UPDATE rest_adjustments SET status='Cancelled' WHERE night_duty_id=%s AND status='Scheduled'", (night_id,))
        _insert_rests(cur, night_id, employee_id, rests)


def cancel_night(night_id):
    with cursor() as cur:
        cur.execute("UPDATE night_duties SET status='Cancelled' WHERE id=%s", (night_id,))
        cur.execute("UPDATE rest_adjustments SET status='Cancelled' WHERE night_duty_id=%s AND status='Scheduled'", (night_id,))


def rests_for_employee(employee_id):
    return fetch_all("SELECT id, night_duty_id, rest_date, rest_hours, is_full_day, status FROM rest_adjustments"
                     " WHERE employee_id=%s ORDER BY rest_date DESC, id DESC", (employee_id,))


def _between(sql, start, end, employee_id):
    params = [start, end]
    if employee_id:
        sql += " AND employee_id=%s"
        params.append(employee_id)
    return fetch_all(sql, tuple(params))


def leaves_between(start, end, employee_id=None):
    return _between("SELECT id, employee_id, leave_date, leave_type FROM leave_records"
                    " WHERE status='Active' AND leave_date BETWEEN %s AND %s", start, end, employee_id)


def comp_offs_between(start, end, employee_id=None):
    return _between("SELECT id, employee_id, taken_on, taken_part FROM comp_off_records"
                    " WHERE status='Active' AND taken_on BETWEEN %s AND %s", start, end, employee_id)


def supports_between(start, end, employee_id=None):
    return _between("SELECT id, employee_id, duty_date, start_time, end_time FROM support_duties"
                    " WHERE status='Active' AND duty_date BETWEEN %s AND %s", start, end, employee_id)


def nights_between(start, end, employee_id=None):
    return _between("SELECT id, employee_id, duty_date, start_time, end_time FROM night_duties"
                    " WHERE status='Active' AND duty_date BETWEEN %s AND %s", start, end, employee_id)


def rests_between(start, end, employee_id=None):
    return _between("SELECT id, employee_id, night_duty_id, rest_date, rest_hours FROM rest_adjustments"
                    " WHERE status='Scheduled' AND rest_date BETWEEN %s AND %s", start, end, employee_id)


def expiring_comp_offs(start, end):
    return fetch_all(
        "SELECT id, employee_id, expiry_date FROM comp_off_records"
        " WHERE status='Active' AND taken_on IS NULL AND expiry_date BETWEEN %s AND %s",
        (start, end))
