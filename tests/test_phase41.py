"""Phase 4.1 hours, alerts and scheduler tests."""
import unittest
from datetime import date
from unittest.mock import patch

from app.services import alert_service, assignment_service as svc, scheduler
from app.services import availability_service, project_service, task_service
from tests.fakes import FakeAlertRepo
from tests.test_phase4 import Base4


class HoursTests(Base4):
    def test_assigned_eight_hours_produces_zero_available_hours(self):
        task = self.make(start_date="2026-12-21", due_date="2026-12-21")
        self.assertIsNone(svc.assign(task, [1], "", {1: "8"}))
        row = next(r for r in availability_service.compute(
            task["start_date"], task["due_date"]) if r["employee"]["id"] == 1)
        self.assertEqual((row["assigned_hours"], row["left_hours"], row["status"]),
                         (8, 0, "Unavailable"))

    def test_date_schedule_counts_each_working_day_separately(self):
        task = self.make(start_date="2026-12-18", due_date="2026-12-21")
        schedule = {
            date(2026, 12, 18): 4,
            date(2026, 12, 21): 8
        }
        self.assertIsNone(svc.assign(task, [1], "", schedule_by_employee={1: schedule}))
        row = next(r for r in availability_service.compute(
            task["start_date"], task["due_date"]) if r["employee"]["id"] == 1)
        self.assertEqual(row["assigned_hours"], 12)
        self.assertEqual([(d["date"], d["assigned_hours"]) for d in row["days"]],
                         [(date(2026, 12, 18), 4), (date(2026, 12, 21), 8)])

    def test_schedule_form_reads_per_date_hours(self):
        task = self.make(start_date="2026-12-18", due_date="2026-12-21")
        form = {
            "schedule_1_2026-12-18": "4",
            "schedule_1_2026-12-21": "8"
        }
        schedule, error = svc.schedule_from_form(form, task, [1])
        self.assertIsNone(error)
        self.assertEqual(schedule[1][date(2026, 12, 18)], 4)
        self.assertEqual(schedule[1][date(2026, 12, 21)], 8)

    def test_eight_hour_limit_names_dates_and_support_duty_message(self):
        first = self.make()
        second = self.make()
        self.assertIsNone(svc.assign(first, [1], "", {1: "8"}))
        error = svc.assign(second, [1], "", {1: "8"})
        self.assertIn("21/12/2026", error)
        self.assertIn("support or night duty", error)

    def test_full_day_off_is_skipped_by_limit(self):
        task = self.make(start_date="2026-12-21", due_date="2026-12-21")
        self.leave(1, "2026-12-21")
        self.assertIsNone(svc.assign(task, [1], "", {1: "8"}))

    def test_existing_null_hours_count_as_zero_and_can_be_set(self):
        task = self.make()
        svc.repo.rows.append({"task_id": task["id"], "employee_id": 1,
                              "assigned_on": svc.repo.tasks.now, "assigned_hours": None,
                              "assign_reason": None, "removed_on": None, "remove_reason": None})
        row = next(r for r in svc.panel(task)["assigned"] if r["employee_id"] == 1)
        self.assertIsNone(row["assigned_hours"])
        self.assertIsNone(svc.set_hours(task, 1, "4"))
        self.assertEqual(svc.repo.rows[-1]["assigned_hours"], 4)

    def test_new_leave_creates_over_8_warning(self):
        task = self.make(start_date="2026-12-21", due_date="2026-12-21")
        svc.assign(task, [1], "", {1: "8"})
        self.leave(1, "2026-12-21")
        self.assertTrue(any("over 8 hours" in w for w in svc.due_date_warnings(task)))


class AlertTests(Base4):
    def setUp(self):
        super().setUp()
        alert_service.repo = FakeAlertRepo()
        alert_service.project_repo = project_service.repo
        alert_service.record_repo = self.records

    def test_sev3_and_due_soon_alerts_are_deduplicated(self):
        task = self.make(priority="SEV-3", start_date="2026-12-16", due_date="2026-12-18")
        alert_service.generate()
        alert_service.generate()
        types = [r["alert_type"] for r in alert_service.repo.rows]
        self.assertEqual(types.count("new_sev3"), 1)
        self.assertEqual(types.count("due_soon"), 1)

    def test_mark_read_and_project_finished_alert(self):
        task = self.make()
        task_service.change_status(task["id"], "Completed", "")
        alert_service.generate()
        self.assertTrue(any(r["alert_type"] == "project_finished" for r in alert_service.repo.rows))
        alert_service.mark_read(alert_service.repo.rows[0]["id"])
        self.assertEqual(alert_service.unread_count(), 0)


class AutomationTests(Base4):
    def test_task_starting_today_is_started_immediately(self):
        task_id, _, errors = task_service.create_task(self.project(), {
            "title": "Starts today", "description": "", "priority": "Medium",
            "start_date": "2026-12-16", "due_date": "2026-12-16",
            "estimated_hours": None
        })
        self.assertFalse(errors)
        self.assertEqual(task_service.get(task_id)["status"], "In Progress")

    def test_weekend_or_holiday_requires_confirmation(self):
        warning = task_service.schedule_warning(date(2026, 12, 19), date(2026, 12, 21))
        self.assertIn("19/12/2026", warning)


class SchedulerTests(unittest.TestCase):
    def test_cycle_runs_start_and_alert_checks(self):
        with patch.object(task_service, "apply_auto_status", return_value=1) as start, \
                patch.object(alert_service, "generate", return_value=None) as alerts:
            scheduler.run_cycle()
        start.assert_called_once_with()
        alerts.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
