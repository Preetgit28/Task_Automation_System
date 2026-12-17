from werkzeug.security import check_password_hash, generate_password_hash

from app.repositories import admin_repo as repo

_DUMMY_HASH = generate_password_hash("not-a-real-password")


def authenticate(email, password):
    """Return the admin row if the credentials are correct, otherwise None."""
    admin = repo.get_by_email((email or "").strip().lower())
    if admin is None:
        check_password_hash(_DUMMY_HASH, password or "")  # same effort whether or not the email exists
        return None
    return admin if check_password_hash(admin["password_hash"], password or "") else None
