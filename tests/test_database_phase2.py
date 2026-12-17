"""Phase 2 database tests. They need MySQL running and database/schema.sql loaded;
they are skipped automatically if the database cannot be reached.
Test data uses the Project ID prefix ZZTEST and is removed afterwards."""
import unittest
from datetime import date

from app import create_app
from app.config import Config
from app.repositories import project_repo, task_repo
from app.repositories.connection import DuplicateError, execute, fetch_one, reset_pool

PREFIX = "ZZTEST"
JOIN = "JOIN tasks t ON t.id = x.task_id JOIN projects p ON p.id = t.project_id WHERE p.project_code LIKE %s"


class Phase2DatabaseTests(unittest.TestCase):
    def setUp(self):
        reset_pool()
        self.ctx = create_app(Config).app_context()
        self.ctx.push()
        try:
            fetch_one("SELECT COUNT(*) AS n FROM task_status_history")
        except Exception as exc:
            self.ctx.pop()
            self.skipTest(f"Database not ready (run database/schema.sql): {exc}")
        self.clean()

    def tearDown(self):
        self.clean()
        self.ctx.pop()

    def clean(self):
        like = (PREFIX + "%",)
        execute("DELETE x FROM task_status_history x " + JOIN, like)
        execute("DELETE x FROM task_due_dates x " + JOIN, like)
        execute("DELETE t FROM tasks t JOIN projects p ON p.id = t.project_id WHERE p.project_code LIKE %s", like)
        execute("DELETE FROM projects WHERE project_code LIKE %s", like)

    def project(self, n=1):
        return project_repo.create({"project_code": f"{PREFIX}{n}", "name": f"Test {n}", "description": None})

    def task(self, pid, **kw):
        d = {"project_id": pid, "title": "Test task", "description": None, "priority": "High",
             "start_date": date(2026, 12, 20), "due_date": date(2026, 12, 30), "estimated_hours": None}
        d.update(kw)
        return task_repo.create_task(d)

    def test_tables_exist(self):
        n = fetch_one("SELECT COUNT(*) AS n FROM information_schema.tables WHERE table_schema=DATABASE() "
                      "AND table_name IN ('projects','tasks','task_due_dates','task_status_history')")["n"]
        self.assertEqual(n, 4)

    def test_duplicate_project_code_rejected(self):
        self.project()
        with self.assertRaises(DuplicateError):
            self.project()

    def test_task_numbers_and_first_records(self):
        pid = self.project()
        t1, t2 = self.task(pid), self.task(pid)
        self.assertEqual((task_repo.get(t1)["task_number"], task_repo.get(t2)["task_number"]), (1, 2))
        self.assertEqual(len(task_repo.due_dates(t1)), 1)
        self.assertEqual(task_repo.history(t1)[0]["new_status"], "Not Started")

    def test_status_change_is_recorded(self):
        t = self.task(self.project())
        task_repo.change_status(t, "Not Started", "Blocked", "Waiting for API", "Admin")
        self.assertEqual(task_repo.get(t)["blocked_reason"], "Waiting for API")
        task_repo.change_status(t, "Blocked", "Completed", None, "Admin")
        row = task_repo.get(t)
        self.assertEqual(row["status"], "Completed")
        self.assertIsNotNone(row["completed_at"])
        self.assertIsNone(row["blocked_reason"])
        self.assertEqual(len(task_repo.history(t)), 3)

    def test_due_date_change_keeps_every_date(self):
        t = self.task(self.project())
        task_repo.change_due_date(t, date(2027, 1, 5), "Client delay")
        self.assertEqual(task_repo.get(t)["due_date"], date(2027, 1, 5))
        self.assertEqual([d["due_date"] for d in task_repo.due_dates(t)], [date(2026, 12, 30), date(2027, 1, 5)])

    def test_auto_start_marks_system_change(self):
        t = self.task(self.project(), start_date=date(2020, 1, 1), due_date=date(2020, 1, 10))
        self.assertGreaterEqual(task_repo.auto_start(date(2020, 1, 2)), 1)
        self.assertEqual(task_repo.get(t)["status"], "In Progress")
        self.assertEqual(task_repo.history(t)[-1]["source"], "System")

    def test_database_rejects_invalid_rows(self):
        pid = self.project()
        base = "INSERT INTO tasks (project_id, task_number, title, priority, start_date, due_date, estimated_hours) VALUES (%s, %s, 'x', %s, %s, %s, %s)"
        with self.assertRaises(Exception):   # start date after due date
            execute(base, (pid, 90, "High", date(2026, 12, 31), date(2026, 12, 30), None))
        with self.assertRaises(Exception):   # zero estimated hours
            execute(base, (pid, 91, "High", date(2026, 12, 20), date(2026, 12, 30), 0))
        with self.assertRaises(Exception):   # unknown priority
            execute(base, (pid, 92, "Urgent", date(2026, 12, 20), date(2026, 12, 30), None))


if __name__ == "__main__":
    unittest.main()
