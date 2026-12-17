"""Phase 1 database tests. They need MySQL running and database/schema.sql loaded;
they are skipped automatically if the database cannot be reached.
Run from the project folder:  python -m unittest discover -s tests -v"""
import unittest

from app import create_app
from app.config import Config
from app.repositories import admin_repo, employee_repo
from app.repositories.connection import DuplicateError, execute, fetch_one, reset_pool

PREFIX = "ZZTEST"


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        reset_pool()
        self.ctx = create_app(Config).app_context()
        self.ctx.push()
        try:
            fetch_one("SELECT 1 AS ok")
            fetch_one("SELECT COUNT(*) AS n FROM employees")
        except Exception as exc:
            self.ctx.pop()
            self.skipTest(f"Database not ready: {exc}")
        self.clean()

    def tearDown(self):
        self.clean()
        self.ctx.pop()

    def clean(self):
        execute("DELETE FROM employees WHERE employee_code LIKE %s", (PREFIX + "%",))
        execute("DELETE FROM admin WHERE email = %s", ("tmp-test@example.com",))

    def new(self, n, **extra):
        d = {"employee_code": f"{PREFIX}{n}", "full_name": f"Test {n}", "email": f"zztest{n}@example.com",
             "designation": None, "joining_date": None}
        d.update(extra)
        return employee_repo.create(d)

    def test_database_name_and_tables(self):
        self.assertEqual(fetch_one("SELECT DATABASE() AS d")["d"].lower(), Config.DB_NAME.lower())
        n = fetch_one("SELECT COUNT(*) AS n FROM information_schema.tables WHERE table_schema=DATABASE() "
                      "AND table_name IN ('admin','employees')")["n"]
        self.assertEqual(n, 2)

    def test_create_with_optional_fields_empty(self):
        e = employee_repo.get(self.new(1))
        self.assertIsNone(e["designation"])
        self.assertIsNone(e["joining_date"])
        self.assertEqual(e["is_active"], 1)

    def test_duplicate_id_and_email_rejected_by_database(self):
        self.new(2)
        with self.assertRaises(DuplicateError):
            self.new(3, employee_code=f"{PREFIX}2")
        with self.assertRaises(DuplicateError):
            self.new(4, email="zztest2@example.com")

    def test_deactivate_keeps_record(self):
        i = self.new(5)
        employee_repo.set_active(i, False)
        self.assertEqual(employee_repo.get(i)["is_active"], 0)
        employee_repo.set_active(i, True)
        self.assertEqual(employee_repo.get(i)["is_active"], 1)

    def test_only_one_admin_allowed(self):
        if admin_repo.count() == 0:
            admin_repo.create("tmp-test@example.com", "x")
        with self.assertRaises(Exception):
            execute("INSERT INTO admin (email, password_hash) VALUES (%s, %s)", ("tmp-test2@example.com", "x"))

    def test_admin_password_is_hashed(self):
        row = fetch_one("SELECT password_hash FROM admin LIMIT 1")
        if row is None:
            self.skipTest("No Admin account yet (run create_admin.py first)")
        self.assertRegex(row["password_hash"], r"^(scrypt|pbkdf2):")


if __name__ == "__main__":
    unittest.main()
