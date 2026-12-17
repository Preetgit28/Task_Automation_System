"""Project rules: validation, uniqueness, closing and reopening."""
import re

from app.repositories import project_repo as repo
from app.repositories.connection import DuplicateError

CODE_RE = re.compile(r"^[A-Za-z0-9-]{1,20}$")


def validate(form, current_id=None):
    code = (form.get("project_code") or "").strip().upper()
    name = (form.get("name") or "").strip()
    description = (form.get("description") or "").strip() or None
    errors = {}
    if not code:
        errors["project_code"] = "Project ID is required."
    elif not CODE_RE.match(code):
        errors["project_code"] = "Use letters, numbers and hyphens only (maximum 20 characters)."
    elif repo.code_exists(code, current_id):
        errors["project_code"] = "This Project ID already exists."
    if not name:
        errors["name"] = "Project name is required."
    elif len(name) > 150:
        errors["name"] = "Project name must be 150 characters or fewer."
    return {"project_code": code, "name": name, "description": description}, errors


def create(form):
    clean, errors = validate(form)
    if errors:
        return None, clean, errors
    try:
        return repo.create(clean), clean, {}
    except DuplicateError:
        return None, clean, {"project_code": "This Project ID already exists."}


def update(project_id, form):
    clean, errors = validate(form, project_id)
    if errors:
        return clean, errors
    try:
        repo.update(project_id, clean)
    except DuplicateError:
        return clean, {"project_code": "This Project ID already exists."}
    return clean, {}


def set_closed(project_id, closed):
    repo.set_status(project_id, "Closed" if closed else "Active")


def list_projects(status, query):
    return repo.list_projects(status if status in ("Active", "Closed") else "all", (query or "").strip())


def get(project_id):
    return repo.get(project_id)
