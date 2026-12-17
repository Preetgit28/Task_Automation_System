from app.repositories.connection import execute, fetch_one


def get_by_email(email):
    return fetch_one("SELECT id, email, password_hash FROM admin WHERE email = %s", (email,))


def count():
    return fetch_one("SELECT COUNT(*) AS n FROM admin")["n"]


def create(email, password_hash):
    return execute("INSERT INTO admin (email, password_hash) VALUES (%s, %s)", (email, password_hash))[0]
