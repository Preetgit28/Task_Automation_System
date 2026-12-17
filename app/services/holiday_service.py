from datetime import date

from app.repositories import holiday_repo as repo
from app.repositories.connection import DuplicateError


def validate(form, current_id=None):
    raw = (form.get("holiday_date") or "").strip()
    name = (form.get("name") or "").strip()
    errors, day = {}, None
    try:
        day = date.fromisoformat(raw)
    except ValueError:
        errors["holiday_date"] = "Enter a valid date."
    if day and repo.date_exists(day, current_id):
        errors["holiday_date"] = "A holiday already exists on this date."
    if not name:
        errors["name"] = "Holiday name is required."
    elif len(name) > 120:
        errors["name"] = "Holiday name must be 120 characters or fewer."
    return {"holiday_date": day, "name": name}, errors


def create(form):
    clean, errors = validate(form)
    if errors:
        return clean, errors
    try:
        repo.create(clean["holiday_date"], clean["name"])
    except DuplicateError:
        return clean, {"holiday_date": "A holiday already exists on this date."}
    return clean, {}


def update(holiday_id, form):
    clean, errors = validate(form, holiday_id)
    if errors:
        return clean, errors
    try:
        repo.update(holiday_id, clean["holiday_date"], clean["name"])
    except DuplicateError:
        return clean, {"holiday_date": "A holiday already exists on this date."}
    return clean, {}


def delete(holiday_id):
    repo.delete(holiday_id)


def list_all():
    return repo.list_all()


def get(holiday_id):
    return repo.get(holiday_id)
