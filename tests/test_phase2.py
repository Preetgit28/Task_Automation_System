"""Phase 2 logic tests (projects and tasks). In-memory data, so MySQL is NOT needed.
Run from the project folder:  python -m unittest discover -s tests -v"""
import re
import unittest
from datetime import date

from app.services import assignment_service, availability_service
from tests.fakes import EmptyAssignmentRepo, FakeAssignmentRepo, FakeHolidayRepo, FakeRecordRepo
from app import clock, create_app
from app.config import Config
from app.services import auth_service, employee_service, project_service, task_service
from tests.fakes import PASSWORD, FakeAdminRepo, FakeEmployeeRepo, FakeProjectRepo, FakeTaskRepo


class Base(unittest.TestCase):
    def setUp(self):
        self._real_today = clock.today
        self.today = date(2026, 12, 16)
        clock.today = lambda: self.today
        self.projects = FakeProjectRepo()
        self.tasks = FakeTaskRepo(self.projects)
        project_service.repo, task_service.repo = self.projects, self.tasks
        task_service.holiday_repo = FakeHolidayRepo()
        auth_service.repo, employee_service.repo = FakeAdminRepo(), FakeEmployeeRepo()
        # Task pages also show assignment and availability, so those need in-memory data too.
        assignment_service.repo = FakeAssignmentRepo(self.tasks, employee_service.repo)
        availability_service.holiday_repo, availability_service.repo = FakeHolidayRepo(), FakeRecordRepo()
        availability_service.assignment_repo = EmptyAssignmentRepo()

    def tearDown(self):
        clock.today = self._real_today

    def project(self, code="PRJ01", closed=False):
        pid, _, err = project_service.create({"project_code": code, "name": "Portal", "description": ""})
        self.assertFalse(err)
        if closed:
            project_service.set_closed(pid, True)
        return project_service.get(pid)

    def task(self, project=None, **kw):
        form = {"title": "Build login", "priority": "High", "start_date": "2026-12-20", "due_date": "2026-12-30", **kw}
        tid, _, err = task_service.create_task(project or self.project(), form)
        self.assertFalse(err, err)
        return tid


class ProjectTests(Base):
    def test_create_and_validate(self):
        _, _, err = project_service.create({"project_code": "", "name": ""})
        self.assertIn("project_code", err)
        self.assertIn("name", err)
        _, _, err = project_service.create({"project_code": "BAD CODE", "name": "x"})
        self.assertIn("project_code", err)

    def test_duplicate_project_id_rejected(self):
        self.project("PRJ01")
        _, _, err = project_service.create({"project_code": "prj01", "name": "Other"})
        self.assertIn("already exists", err["project_code"])

    def test_edit_keeps_own_id(self):
        p = self.project()
        _, err = project_service.update(p["id"], {"project_code": "PRJ01", "name": "Renamed", "description": "d"})
        self.assertFalse(err)
        self.assertEqual(project_service.get(p["id"])["name"], "Renamed")

    def test_closed_project_blocks_changes_and_reopens(self):
        p = self.project()
        tid = self.task(p)
        project_service.set_closed(p["id"], True)
        closed = project_service.get(p["id"])
        _, _, err = task_service.create_task(closed, {"title": "x", "priority": "Low", "start_date": "2026-12-20", "due_date": "2026-12-21"})
        self.assertIn("_", err)
        self.assertIn("closed", task_service.change_status(tid, "Blocked", "r"))
        project_service.set_closed(p["id"], False)
        self.assertIsNone(task_service.change_status(tid, "Blocked", "waiting"))


class TaskCreateTests(Base):
    def test_task_numbers_per_project(self):
        p1, p2 = self.project("PRJ01"), self.project("PRJ02")
        codes = [task_service.get(self.task(p)) ["task_code"] for p in (p1, p1, p2)]
        self.assertEqual(codes, ["PRJ01-T001", "PRJ01-T002", "PRJ02-T001"])

    def test_new_task_has_first_due_date_and_history(self):
        tid = self.task()
        t = task_service.get(tid)
        self.assertEqual(t["status"], "Not Started")
        self.assertEqual(len(task_service.due_dates(tid)), 1)
        self.assertEqual(task_service.history(tid)[0]["new_status"], "Not Started")

    def test_validation(self):
        p = self.project()
        bad = [({"title": ""}, "title"), ({"priority": "Urgent"}, "priority"),
               ({"start_date": "2026-12-31"}, "start_date"), ({"due_date": "nope"}, "due_date"),
               ({"estimated_hours": "0"}, "estimated_hours"), ({"estimated_hours": "-1"}, "estimated_hours"),
               ({"estimated_hours": "abc"}, "estimated_hours"), ({"estimated_hours": "1.234"}, "estimated_hours")]
        for override, key in bad:
            form = {"title": "T", "priority": "High", "start_date": "2026-12-20", "due_date": "2026-12-30", **override}
            _, _, err = task_service.create_task(p, form)
            self.assertIn(key, err, override)

    def test_optional_hours(self):
        p = self.project()
        t = task_service.get(self.task(p, estimated_hours="2.5"))
        self.assertEqual(str(t["estimated_hours"]), "2.5")
        self.assertIsNone(task_service.get(self.task(p, estimated_hours=""))["estimated_hours"])

    def test_sev3_listed_first_and_overdue_label(self):
        p = self.project()
        self.task(p, title="low", priority="Low")
        self.task(p, title="urgent", priority="SEV-3")
        self.assertEqual(task_service.list_tasks()[0]["priority"], "SEV-3")
        late = self.task(p, title="late", start_date="2026-12-01", due_date="2026-12-10")
        self.assertTrue(task_service.get(late)["is_overdue"])
        task_service.change_status(late, "Completed", None)
        self.assertFalse(task_service.get(late)["is_overdue"])


class StatusTests(Base):
    def test_blocked_needs_reason(self):
        tid = self.task()
        self.assertIn("reason", task_service.change_status(tid, "Blocked", " "))
        self.assertIsNone(task_service.change_status(tid, "Blocked", "Waiting for API"))
        t = task_service.get(tid)
        self.assertEqual((t["status"], t["blocked_reason"]), ("Blocked", "Waiting for API"))
        task_service.change_status(tid, "In Progress", None)
        self.assertIsNone(task_service.get(tid)["blocked_reason"])

    def test_invalid_transition_rejected(self):
        tid = self.task()
        task_service.change_status(tid, "In Progress", None)
        self.assertIn("not allowed", task_service.change_status(tid, "Not Started", None))

    def test_complete_and_reopen_recorded(self):
        tid = self.task()
        self.assertIsNone(task_service.change_status(tid, "Completed", None))
        self.assertIsNotNone(task_service.get(tid)["completed_at"])
        self.assertIsNone(task_service.change_status(tid, "In Progress", "More work needed"))
        t = task_service.get(tid)
        self.assertEqual(t["status"], "In Progress")
        self.assertIsNone(t["completed_at"])
        self.assertEqual([h["new_status"] for h in task_service.history(tid)],
                         ["Not Started", "Completed", "In Progress"])

    def test_auto_start_on_start_date(self):
        p = self.project()
        due_today = self.task(p, start_date="2026-12-16")
        later = self.task(p, start_date="2026-12-17")
        closed_p = self.project("PRJ02")
        in_closed = self.task(closed_p, start_date="2026-12-10")
        project_service.set_closed(closed_p["id"], True)
        self.assertEqual(task_service.apply_auto_status(), 0)
        self.assertEqual(task_service.get(due_today)["status"], "In Progress")
        self.assertEqual(task_service.history(due_today)[-1]["source"], "System")
        self.assertEqual(task_service.get(later)["status"], "Not Started")
        self.assertEqual(task_service.get(in_closed)["status"], "In Progress")
        self.assertEqual(task_service.apply_auto_status(), 0)  # safe to repeat


class DueDateTests(Base):
    def change(self, tid, new="2027-01-05", reason="Client delay"):
        return task_service.change_due_date(tid, {"new_due_date": new, "reason": reason})

    def test_window_opens_one_day_before_due_date(self):
        tid = self.task(due_date="2026-12-30")
        self.today = date(2026, 12, 28)
        self.assertIn("29/12/2026", self.change(tid))
        self.assertFalse(task_service.can_change_due_date(task_service.get(tid)))
        self.today = date(2026, 12, 29)
        self.assertTrue(task_service.can_change_due_date(task_service.get(tid)))
        self.assertIsNone(self.change(tid))

    def test_allowed_any_time_after_due_date_until_completed(self):
        tid = self.task(due_date="2026-12-30")
        self.today = date(2027, 2, 1)
        self.assertIsNone(self.change(tid, new="2027-02-10"))
        task_service.change_status(tid, "Completed", None)
        self.assertIn("completed", self.change(tid, new="2027-02-20"))

    def test_due_date_list_keeps_every_date(self):
        tid = self.task(due_date="2026-12-30")
        self.today = date(2026, 12, 30)
        self.assertIsNone(self.change(tid, new="2027-01-05", reason="Client delay"))
        self.today = date(2027, 1, 4)  # the window for the new due date opens one day before it
        self.assertIsNone(self.change(tid, new="2027-01-12", reason="More changes"))
        dates = [(str(d["due_date"]), d["reason"]) for d in task_service.due_dates(tid)]
        self.assertEqual(dates, [("2026-12-30", None), ("2027-01-05", "Client delay"), ("2027-01-12", "More changes")])
        self.assertEqual(str(task_service.get(tid)["due_date"]), "2027-01-12")

    def test_rules(self):
        tid = self.task(start_date="2026-12-20", due_date="2026-12-30")
        self.today = date(2026, 12, 30)
        self.assertIn("reason", self.change(tid, reason=""))
        self.assertIn("same", self.change(tid, new="2026-12-30"))
        self.assertIn("past", self.change(tid, new="2026-12-29"))
        self.assertIn("valid", self.change(tid, new="bad"))

    def test_edit_cannot_change_due_date_or_started_task_start_date(self):
        tid = self.task()
        t = task_service.get(tid)
        task_service.update_task(t, {"title": "Renamed", "priority": "Low", "start_date": "2026-12-22", "due_date": "2030-01-01"})
        t = task_service.get(tid)
        self.assertEqual((t["title"], t["priority"], str(t["start_date"]), str(t["due_date"])), ("Renamed", "Low", "2026-12-22", "2026-12-30"))
        task_service.change_status(tid, "In Progress", None)
        task_service.update_task(task_service.get(tid), {"title": "Renamed", "priority": "Low", "start_date": "2026-12-25"})
        self.assertEqual(str(task_service.get(tid)["start_date"]), "2026-12-22")


class RouteTests(Base):
    def setUp(self):
        super().setUp()
        self.c = create_app(Config).test_client()

    def token(self, url="/login"):
        return re.search(r'name="csrf_token" value="([^"]+)"', self.c.get(url).get_data(as_text=True)).group(1)

    def login(self):
        self.c.post("/login", data={"email": "owner@example.com", "password": PASSWORD, "csrf_token": self.token()})

    def test_pages_require_login(self):
        for url in ("/projects/", "/projects/new", "/projects/1", "/tasks/", "/tasks/1", "/projects/1/tasks/new"):
            r = self.c.get(url)
            self.assertEqual(r.status_code, 302, url)
            self.assertIn("/login", r.headers["Location"])

    def test_project_and_task_flow_in_browser(self):
        self.login()
        r = self.c.post("/projects/new", data={"project_code": "PRJ01", "name": "Portal", "description": "d",
                                                "csrf_token": self.token("/projects/new")})
        self.assertEqual(r.status_code, 302)
        form = self.c.get("/projects/1/tasks/new").get_data(as_text=True)
        self.assertNotIn("needed", form.lower())          # no "number of employees needed" field
        r = self.c.post("/projects/1/tasks/new", data={"title": "Build login", "priority": "SEV-3", "start_date": "2026-12-20",
                        "due_date": "2026-12-30", "confirm_schedule": "1",
                        "csrf_token": self.token("/projects/1/tasks/new")})
        self.assertEqual(r.status_code, 302)
        page = self.c.get("/tasks/1").get_data(as_text=True)
        self.assertIn("PRJ01-T001", page)
        self.assertIn("Original due date", page)

    def test_overdue_task_shows_prompt(self):
        self.login()
        tid = self.task(due_date="2026-12-30", start_date="2026-12-01")
        self.today = date(2027, 1, 3)
        page = self.c.get(f"/tasks/{tid}").get_data(as_text=True)
        self.assertIn("Due date passed", page)
        self.assertIn("Change Due Date", page)

    def test_blocked_without_reason_shows_error(self):
        self.login()
        tid = self.task()
        r = self.c.post(f"/tasks/{tid}/status", data={"new_status": "Blocked", "reason": "",
                        "csrf_token": self.token(f"/tasks/{tid}")}, follow_redirects=True)
        self.assertIn("A reason is required when a task is Blocked.", r.get_data(as_text=True))

    def test_post_without_csrf_rejected(self):
        self.login()
        self.assertEqual(self.c.post("/projects/new", data={"project_code": "X", "name": "Y"}).status_code, 400)


if __name__ == "__main__":
    unittest.main()
