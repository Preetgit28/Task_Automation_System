from app.repositories.connection import execute, fetch_all, fetch_one


def list_all():
    return fetch_all("SELECT id, holiday_date, name FROM holidays ORDER BY holiday_date")


def get(holiday_id):
    return fetch_one("SELECT id, holiday_date, name FROM holidays WHERE id = %s", (holiday_id,))


def date_exists(day, exclude_id=None):
    return fetch_one("SELECT id FROM holidays WHERE holiday_date = %s AND id <> %s", (day, exclude_id or 0)) is not None


def create(day, name):
    return execute("INSERT INTO holidays (holiday_date, name) VALUES (%s, %s)", (day, name))[0]


def update(holiday_id, day, name):
    execute("UPDATE holidays SET holiday_date=%s, name=%s WHERE id=%s", (day, name, holiday_id))


def delete(holiday_id):
    execute("DELETE FROM holidays WHERE id=%s", (holiday_id,))


def dates_between(start, end):
    rows = fetch_all("SELECT holiday_date FROM holidays WHERE holiday_date BETWEEN %s AND %s", (start, end))
    return {r["holiday_date"] for r in rows}
