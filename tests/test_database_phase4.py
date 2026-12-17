"""Phase 4 database tests. They need MySQL and database/schema.sql loaded; otherwise they are skipped.
Test data uses the prefix ZZP4 and is removed afterwards."""
import unittest
from datetime import date

from app import create_app
from app.config import Config
from app.repositories import assignment_repo, employee_repo, project_repo, task_repo
from app.repositories.connection import DuplicateError, execute, fetch_one, reset_pool

LIKE = ("ZZP4%",)


class Phase4DatabaseTests(unittest.TestCase):
    def setUp(self):
        reset_pool()
        self.ctx = create_app(Config).app_context()
        self.ctx.push()
        try:
            fetch_one("SELECT COUNT(*) AS n FROM task_assignments")
        except Exception as exc:
            self.ctx.pop()
            self.skipTest(f"Database not ready (run database/schema.sql): {exc}")
        self.clean()
        self.a, self.b = (employee_repo.create({"employee_code": f"ZZP4{n}", "full_name": f"Phase4 {n}",
                          "email": f"zzp4{n}@example.com", "designation": None, "joining_date": None}) for n in "AB")
        project = project_repo.create({"project_code": "ZZP4", "name": "Test", "description": None})
        self.task = task_repo.create_task({"project_id": project, "title": "T", "description": None, "priority": "Low",
                                           "start_date": date(2099, 6, 1), "due_date": date(2099, 6, 5),
                                           "estimated_hours": None})

    def tearDown(self):
        self.clean()
        self.ctx.pop()

    def clean(self):
        execute("DELETE a FROM task_assignments a JOIN employees e ON e.id=a.employee_id WHERE e.employee_code LIKE %s", LIKE)
        for table in ("task_due_dates", "task_status_history"):
            execute(f"DELETE x FROM {table} x JOIN tasks t ON t.id=x.task_id JOIN projects p ON p.id=t.project_id"
                    " WHERE p.project_code LIKE %s", LIKE)
        execute("DELETE t FROM tasks t JOIN projects p ON p.id=t.project_id WHERE p.project_code LIKE %s", LIKE)
        execute("DELETE FROM projects WHERE project_code LIKE %s", LIKE)
        execute("DELETE FROM employees WHERE employee_code LIKE %s", LIKE)

    def current(self):
        return [r["employee_id"] for r in assignment_repo.for_task(self.task) if r["removed_on"] is None]

    def test_assign_remove_reassign(self):
        assignment_repo.add(self.task, [self.a], None)
        with self.assertRaises(DuplicateError):
            assignment_repo.add(self.task, [self.b, self.a], None)
        self.assertEqual(self.current(), [self.a])          # all or none
        assignment_repo.remove(self.task, self.a, "Test")
        assignment_repo.add(self.task, [self.a], "Again")
        self.assertEqual(len(assignment_repo.for_task(self.task)), 2)

    def test_open_work_and_handover(self):
        assignment_repo.add(self.task, [self.a], None)
        self.assertIn(self.a, [r["employee_id"] for r in assignment_repo.open_work()])
        assignment_repo.handover(self.a, [(self.task, self.b, False)], "Employee deactivated")
        self.assertEqual(self.current(), [self.b])
        self.assertFalse(employee_repo.get(self.a)["is_active"])

    def test_removal_without_reason_refused_by_database(self):
        assignment_repo.add(self.task, [self.a], None)
        with self.assertRaises(Exception):
            execute("UPDATE task_assignments SET removed_on=NOW() WHERE task_id=%s", (self.task,))


if __name__ == "__main__":
    unittest.main()
