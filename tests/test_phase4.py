"""Phase 4 logic tests (recommendation and assignment). In-memory data, so MySQL is NOT needed."""
import re
import unittest
from datetime import date

from app.services import assignment_service as svc
from app.services import employee_service, task_service
from tests.fakes import PASSWORD
from tests.test_phase3 import Base3

D = date  # "today" in these tests is Wednesday 16/12/2026


class Base4(Base3):  # employees: 1 Asha, 2 Ravi (active), 3 Meera (inactive)
    def setUp(self):
        super().setUp()
        from app.services import availability_service
        availability_service.assignment_repo = svc.repo

    def make(self, project=None, **kw):
        self.project_row = project or getattr(self, "project_row", None) or self.project()
        return task_service.get(self.task(self.project_row, **kw))

    def names(self, rows):
        return [r["employee"]["full_name"] for r in rows]


class DateTests(Base4):
    def test_future_started_and_overdue_windows(self):
        self.assertEqual(svc.check_window(self.make()), (D(2026, 12, 20), D(2026, 12, 30)))
        started = self.make(start_date="2026-12-14", due_date="2026-12-24")
        self.assertEqual(svc.check_window(started), (D(2026, 12, 16), D(2026, 12, 24)))
        late = self.make(start_date="2026-12-01", due_date="2026-12-15")
        self.assertEqual(svc.check_window(late), (D(2026, 12, 1), D(2026, 12, 16)))

    def test_overdue_on_a_weekend_checks_the_next_working_day(self):
        late = self.make(start_date="2026-12-01", due_date="2026-12-15")
        self.today = D(2026, 12, 19)  # Saturday
        self.assertEqual(svc.check_window(late), (D(2026, 12, 1), D(2026, 12, 19)))


class RankingTests(Base4):
    def test_equal_workload_ordered_by_name_and_inactive_left_out(self):
        self.assertEqual(self.names(svc.panel(self.make())["others"]), ["Asha", "Ravi"])

    def test_workload_counts_in_progress_only(self):
        busy, waiting, target = self.make(), self.make(), self.make()
        svc.assign(busy, [1], "")
        svc.assign(waiting, [2], "")
        task_service.change_status(busy["id"], "In Progress", "")
        rows = svc.panel(target)["others"]
        self.assertEqual(self.names(rows), ["Ravi", "Asha"])
        self.assertEqual([(r["workload"], r["not_started"]) for r in rows], [(0, 1), (1, 0)])

    def test_available_comes_before_partly_available(self):
        self.leave(1, "2026-12-21")
        rows = svc.panel(self.make())["others"]
        self.assertEqual(self.names(rows), ["Ravi", "Asha"])
        self.assertEqual(rows[1]["full_off_dates"], [D(2026, 12, 21)])

    def test_half_day_leave_stays_available(self):
        self.leave(1, "2026-12-21", "First Half")
        row = next(r for r in svc.panel(self.make())["others"] if r["employee"]["id"] == 1)
        self.assertEqual((row["status"], row["lost_hours"]), ("Available", 4))

    def test_warning_and_next_free_date_when_no_one_is_available(self):
        task = self.make(start_date="2026-12-21", due_date="2026-12-22")
        self.assertIsNone(svc.panel(task)["warning"])
        for who in (1, 2):
            self.leave(who, "2026-12-21")
        self.assertEqual(svc.panel(task)["warning"]["next_free"], D(2026, 12, 22))

    def test_sev3_lists_people_on_lower_priority_tasks(self):
        low = self.make(priority="Low")
        svc.assign(low, [1], "", {1: "4"})
        urgent = self.make(priority="SEV-3", start_date="2026-12-21", due_date="2026-12-22")
        self.assertEqual(svc.panel(urgent)["movable"], [])   # someone is Available
        self.leave(1, "2026-12-21", "First Half")
        self.leave(2, "2026-12-21")
        movable = svc.panel(urgent)["movable"]
        self.assertEqual(self.names(movable), ["Asha"])
        self.assertEqual(movable[0]["tasks"][0]["task_code"], "PRJ01-T001")


class AssignmentTests(Base4):
    def test_assign_remove_and_history(self):
        task = self.make()
        self.assertIsNone(svc.assign(task, [1, 2], ""))
        self.assertIn("already", svc.assign(task, [1], ""))
        self.assertIn("reason", svc.remove(task, 1, "  "))
        self.assertIsNone(svc.remove(task, 1, "Moved to support"))
        data = svc.panel(task)
        self.assertEqual([a["employee_id"] for a in data["assigned"]], [2])
        self.assertEqual(len(data["history"]), 2)
        self.assertIsNone(svc.assign(task, [1], "Back"))     # can be assigned again

    def test_inactive_empty_completed_and_closed_are_refused(self):
        task = self.make()
        self.assertIn("active", svc.assign(task, [3], ""))
        self.assertIn("Select", svc.assign(task, [], ""))
        task_service.change_status(task["id"], "Completed", "")
        self.assertIn("completed", svc.assign(task_service.get(task["id"]), [1], ""))
        closed = self.make(self.project("PRJ02"))
        from app.services import project_service
        project_service.set_closed(closed["project_id"], True)
        self.assertIn("closed", svc.assign(task_service.get(closed["id"]), [1], ""))

    def test_due_date_warnings(self):
        task = self.make()
        svc.assign(task, [1], "")
        self.assertEqual(svc.due_date_warnings(task), [])
        self.leave(1, "2026-12-21")
        self.assertIn("21/12/2026", svc.due_date_warnings(task)[0])

    def test_handover_moves_only_chosen_tasks(self):
        first, second = self.make(), self.make()
        for t in (first, second):
            svc.assign(t, [1], "", {1: "4"})
        self.assertIsNone(svc.deactivate_with_handover(1, {f"replace_{first['id']}": "2"}))
        self.assertFalse(employee_service.get(1)["is_active"])
        self.assertEqual([a["employee_id"] for a in svc.panel(first)["assigned"]], [2])
        self.assertEqual([a["employee_id"] for a in svc.panel(second)["assigned"]], [1])

    def test_bad_replacement_changes_nothing(self):
        task = self.make()
        svc.assign(task, [1], "")
        self.assertIsNotNone(svc.deactivate_with_handover(1, {f"replace_{task['id']}": "3"}))
        self.assertTrue(employee_service.get(1)["is_active"])


class PageTests(Base4):
    def setUp(self):
        super().setUp()
        from app import create_app
        from app.config import Config
        self.c = create_app(Config).test_client()
        self.post("/login", "/login", email="owner@example.com", password=PASSWORD)

    def post(self, url, token_page, **data):
        html = self.c.get(token_page).get_data(as_text=True)
        data["csrf_token"] = re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)
        return self.c.post(url, data=data, follow_redirects=True).get_data(as_text=True)

    def test_assign_remove_and_deactivate_from_the_pages(self):
        page = f"/tasks/{self.make()['id']}"
        self.assertIn("Recommended Employees", self.c.get(page).get_data(as_text=True))
        self.assertIn("Employees assigned.", self.post(page + "/assign", page, employee_id="1"))
        html = self.post("/employees/1/status", "/employees/", action="deactivate")
        self.assertIn("Choose who takes over", html)
        self.assertTrue(employee_service.get(1)["is_active"])
        self.assertIn("removed", self.post(page + "/unassign/1", page, reason="Wrong person"))
        self.assertIn("Employee deactivated.", self.post("/employees/1/status", "/employees/", action="deactivate"))


if __name__ == "__main__":
    unittest.main()
