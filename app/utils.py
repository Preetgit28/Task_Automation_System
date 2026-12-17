from functools import wraps

from flask import redirect, session, url_for


def login_required(view):
    """Server-side check: pages are blocked unless the Admin is logged in."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "admin_id" not in session:
            return redirect(url_for("auth.login"))
        return view(*args, **kwargs)
    return wrapped
