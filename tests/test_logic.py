"""Phase 1 logic tests. They use in-memory data, so MySQL is NOT needed.
Run from the project folder:  python -m unittest discover -s tests -v"""
import re
import unittest

from app import create_app
from app.config import Config
from app.services import assignment_service, auth_service, employee_service, project_service, task_service
from tests.fakes import (FakeAssignmentRepo, PASSWORD, FakeAdminRepo, FakeEmployeeRepo, FakeProjectRepo, FakeTaskRepo)

class T(unittest.TestCase):
    def setUp(self):
        self.repo = FakeEmployeeRepo()
        auth_service.repo = FakeAdminRepo()
        employee_service.repo = self.repo
        self.projects = FakeProjectRepo()
        project_service.repo = self.projects
        task_service.repo = FakeTaskRepo(self.projects)
        assignment_service.repo = FakeAssignmentRepo(task_service.repo, self.repo)
        self.c = create_app(Config).test_client()

    def token(self, url="/login"):
        html = self.c.get(url).get_data(as_text=True)
        return re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)

    def login(self, password=PASSWORD):
        return self.c.post("/login", data={"email": "owner@example.com", "password": password, "csrf_token": self.token()})

    def add(self, code="EMP001", name="Asha Rao", email="asha@example.com", **extra):
        data = {"employee_code": code, "full_name": name, "email": email, "csrf_token": self.token("/employees/new"), **extra}
        return self.c.post("/employees/new", data=data)

    # --- access control and login ---
    def test_pages_require_login(self):
        for url in ("/", "/employees/", "/employees/new", "/employees/1/edit"):
            r = self.c.get(url)
            self.assertEqual(r.status_code, 302, url)
            self.assertIn("/login", r.headers["Location"])

    def test_wrong_password_rejected(self):
        r = self.login("wrong-password")
        self.assertIn(b"Invalid email or password.", r.data)

    def test_correct_login_and_logout(self):
        self.assertEqual(self.login().status_code, 302)
        self.assertEqual(self.c.get("/").status_code, 200)
        self.c.post("/logout", data={"csrf_token": self.token("/")})
        self.assertEqual(self.c.get("/").status_code, 302)

    def test_post_without_csrf_token_rejected(self):
        self.assertEqual(self.c.post("/login", data={"email": "owner@example.com", "password": PASSWORD}).status_code, 400)

    def test_status_change_blocked_when_logged_out(self):
        r = self.c.post("/employees/1/status", data={"action": "deactivate", "csrf_token": self.token()})
        self.assertEqual(r.status_code, 302)
        self.assertIn("/login", r.headers["Location"])

    # --- employees ---
    def test_add_with_optional_fields_blank(self):
        self.login()
        self.assertEqual(self.add().status_code, 302)
        e = self.repo.rows[1]
        self.assertIsNone(e["designation"])
        self.assertIsNone(e["joining_date"])
        self.assertEqual(e["employee_code"], "EMP001")

    def test_add_with_optional_fields_filled(self):
        self.login()
        self.add(designation="Developer", joining_date="2026-01-05")
        e = self.repo.rows[1]
        self.assertEqual(e["designation"], "Developer")
        self.assertEqual(str(e["joining_date"]), "2026-01-05")

    def test_required_fields(self):
        self.login()
        r = self.add(code="", name="", email="")
        html = r.get_data(as_text=True)
        for msg in ("Employee ID is required.", "Full name is required.", "Email is required."):
            self.assertIn(msg, html)
        self.assertEqual(len(self.repo.rows), 0)

    def test_duplicate_id_and_email_rejected(self):
        self.login()
        self.add()
        self.assertIn("already exists", self.add(code="emp001", email="other@example.com").get_data(as_text=True))
        self.assertIn("already exists", self.add(code="EMP002", email="ASHA@example.com").get_data(as_text=True))
        self.assertEqual(len(self.repo.rows), 1)

    def test_invalid_email_date_and_id(self):
        self.login()
        html = self.add(code="EMP 9", email="not-an-email", joining_date="31/02/2026").get_data(as_text=True)
        self.assertIn("Enter a valid email address.", html)
        self.assertIn("Enter a valid date.", html)
        self.assertIn("letters, numbers and hyphens", html.lower())

    def test_edit_keeps_own_id_and_updates(self):
        self.login()
        self.add()
        r = self.c.post("/employees/1/edit", data={"employee_code": "EMP001", "full_name": "Asha R. Rao",
                        "email": "asha@example.com", "csrf_token": self.token("/employees/1/edit")})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.repo.rows[1]["full_name"], "Asha R. Rao")

    def test_deactivate_keeps_record_and_filters(self):
        self.login()
        self.add()
        self.c.post("/employees/1/status", data={"action": "deactivate", "csrf_token": self.token("/employees/")})
        self.assertEqual(self.repo.rows[1]["is_active"], 0)
        self.assertNotIn("Asha Rao", self.c.get("/employees/?status=active").get_data(as_text=True))
        self.assertIn("Asha Rao", self.c.get("/employees/?status=inactive").get_data(as_text=True))
        self.assertIn("Asha Rao", self.c.get("/employees/?status=all").get_data(as_text=True))
        self.c.post("/employees/1/status", data={"action": "activate", "csrf_token": self.token("/employees/")})
        self.assertEqual(self.repo.rows[1]["is_active"], 1)

    def test_search_and_missing_employee(self):
        self.login()
        self.add()
        self.add(code="EMP002", name="Ravi Shah", email="ravi@example.com")
        html = self.c.get("/employees/?status=all&q=ravi").get_data(as_text=True)
        self.assertIn("Ravi Shah", html)
        self.assertNotIn("Asha Rao", html)
        self.assertEqual(self.c.get("/employees/999/edit").status_code, 404)

    def test_no_phone_field(self):
        self.login()
        self.assertNotIn(b"phone", self.c.get("/employees/new").data.lower())


if __name__ == "__main__":
    unittest.main()
