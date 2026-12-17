"""Employee rules: validation, uniqueness and activation. No SQL here."""
import re
from datetime import date

from app.repositories import employee_repo as repo
from app.repositories.connection import DuplicateError

CODE_RE = re.compile(r"^[A-Za-z0-9-]{1,20}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def validate(form, current_id=None):
    """Return (clean_values, errors)."""
    code = (form.get("employee_code") or "").strip().upper()
    name = (form.get("full_name") or "").strip()
    email = (form.get("email") or "").strip().lower()
    designation = (form.get("designation") or "").strip() or None
    joining_raw = (form.get("joining_date") or "").strip()
    errors, joining = {}, None

    if not code:
        errors["employee_code"] = "Employee ID is required."
    elif not CODE_RE.match(code):
        errors["employee_code"] = "Use letters, numbers and hyphens only (maximum 20 characters)."
    elif repo.code_exists(code, current_id):
        errors["employee_code"] = "This Employee ID already exists."

    if not name:
        errors["full_name"] = "Full name is required."
    elif len(name) > 120:
        errors["full_name"] = "Full name must be 120 characters or fewer."

    if not email:
        errors["email"] = "Email is required."
    elif len(email) > 190 or not EMAIL_RE.match(email):
        errors["email"] = "Enter a valid email address."
    elif repo.email_exists(email, current_id):
        errors["email"] = "This email already exists."

    if designation and len(designation) > 100:
        errors["designation"] = "Designation must be 100 characters or fewer."

    if joining_raw:
        try:
            joining = date.fromisoformat(joining_raw)
        except ValueError:
            errors["joining_date"] = "Enter a valid date."

    return {"employee_code": code, "full_name": name, "email": email,
            "designation": designation, "joining_date": joining}, errors


def _save(action):
    try:
        return action(), None
    except DuplicateError:
        return None, {"employee_code": "Employee ID or email already exists."}


def create(form):
    clean, errors = validate(form)
    if errors:
        return None, clean, errors
    new_id, dup = _save(lambda: repo.create(clean))
    return new_id, clean, dup or {}


def update(employee_id, form):
    clean, errors = validate(form, employee_id)
    if errors:
        return clean, errors
    _, dup = _save(lambda: repo.update(employee_id, clean))
    return clean, dup or {}


def set_active(employee_id, active):
    repo.set_active(employee_id, active)


def list_employees(status, query):
    return repo.list_employees(status if status in ("active", "inactive") else "all", (query or "").strip())


def get(employee_id):
    return repo.get(employee_id)
