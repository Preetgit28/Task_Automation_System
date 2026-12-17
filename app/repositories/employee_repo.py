from app.repositories.connection import execute, fetch_all, fetch_one

COLUMNS = "id, employee_code, full_name, email, designation, joining_date, is_active"


def list_employees(status="all", query=""):
    sql, params = f"SELECT {COLUMNS} FROM employees WHERE 1=1", []
    if status == "active":
        sql += " AND is_active = 1"
    elif status == "inactive":
        sql += " AND is_active = 0"
    if query:
        sql += " AND (full_name LIKE %s OR employee_code LIKE %s OR email LIKE %s)"
        like = f"%{query}%"
        params += [like, like, like]
    return fetch_all(sql + " ORDER BY full_name", tuple(params))


def get(employee_id):
    return fetch_one(f"SELECT {COLUMNS} FROM employees WHERE id = %s", (employee_id,))


def code_exists(code, exclude_id=None):
    return fetch_one("SELECT id FROM employees WHERE employee_code = %s AND id <> %s", (code, exclude_id or 0)) is not None


def email_exists(email, exclude_id=None):
    return fetch_one("SELECT id FROM employees WHERE email = %s AND id <> %s", (email, exclude_id or 0)) is not None


def create(d):
    return execute(
        "INSERT INTO employees (employee_code, full_name, email, designation, joining_date) VALUES (%s,%s,%s,%s,%s)",
        (d["employee_code"], d["full_name"], d["email"], d["designation"], d["joining_date"]))[0]


def update(employee_id, d):
    execute(
        "UPDATE employees SET employee_code=%s, full_name=%s, email=%s, designation=%s, joining_date=%s WHERE id=%s",
        (d["employee_code"], d["full_name"], d["email"], d["designation"], d["joining_date"], employee_id))


def set_active(employee_id, active):
    execute("UPDATE employees SET is_active=%s WHERE id=%s", (1 if active else 0, employee_id))
