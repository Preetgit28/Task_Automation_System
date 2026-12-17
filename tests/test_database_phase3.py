"""Phase 3 database tests. They need MySQL running and database/schema.sql loaded;
they are skipped automatically if the database cannot be reached.
Test data uses the employee ID prefix ZZP3 and the holiday date 2099-12-25, and is removed afterwards."""
import unittest
from datetime import date, time
from decimal import Decimal

from app import create_app
from app.config import Config
from app.repositories import employee_repo, holiday_repo, record_repo
from app.repositories.connection import DuplicateError, execute, fetch_one, reset_pool
from app.services import availability_calc as calc

PREFIX = "ZZP3"
LIKE = (PREFIX + "%",)
HOLIDAY = date(2099, 12, 25)


class Phase3DatabaseTests(unittest.TestCase):
    def setUp(self):
        reset_pool()
        self.ctx = create_app(Config).app_context()
        self.ctx.push()
        try:
            fetch_one("SELECT COUNT(*) AS n FROM rest_adjustments")
        except Exception as exc:
            self.ctx.pop()
            self.skipTest(f"Database not ready (run database/schema.sql): {exc}")
        self.clean()
        self.emp = employee_repo.create({"employee_code": f"{PREFIX}1", "full_name": "Phase3 Test", "email": "zzp3@example.com",
                                         "designation": None, "joining_date": None})

    def tearDown(self):
        self.clean()
        self.ctx.pop()

    def clean(self):
        for table in ("rest_adjustments", "night_duties", "support_duties", "comp_off_records", "leave_records"):
            execute(f"DELETE x FROM {table} x JOIN employees e ON e.id = x.employee_id WHERE e.employee_code LIKE %s", LIKE)
        execute("DELETE FROM employees WHERE employee_code LIKE %s", LIKE)
        execute("DELETE FROM holidays WHERE holiday_date = %s", (HOLIDAY,))

    def test_tables_exist(self):
        n = fetch_one("SELECT COUNT(*) AS n FROM information_schema.tables WHERE table_schema=DATABASE() AND table_name IN "
                      "('holidays','leave_records','comp_off_records','support_duties','night_duties','rest_adjustments')")["n"]
        self.assertEqual(n, 6)

    def test_holiday_unique_and_range_lookup(self):
        holiday_repo.create(HOLIDAY, "Test holiday")
        with self.assertRaises(DuplicateError):
            holiday_repo.create(HOLIDAY, "Again")
        self.assertIn(HOLIDAY, holiday_repo.dates_between(date(2099, 12, 1), date(2099, 12, 31)))

    def test_leave_saved_found_and_cancelled(self):
        rid = record_repo.create("leave", self.emp, {"leave_date": date(2099, 6, 1), "leave_type": "First Half", "reason": None})
        self.assertEqual([r["id"] for r in record_repo.leaves_between(date(2099, 6, 1), date(2099, 6, 1), self.emp)], [rid])
        record_repo.cancel("leave", rid)
        self.assertEqual(record_repo.leaves_between(date(2099, 6, 1), date(2099, 6, 1), self.emp), [])
        with self.assertRaises(Exception):
            execute("INSERT INTO leave_records (employee_id, leave_date, leave_type) VALUES (%s, '2099-06-02', 'Quarter Day')", (self.emp,))

    def test_comp_off_rules_enforced_by_database(self):
        ins = ("INSERT INTO comp_off_records (employee_id, worked_date, duration, expiry_date, taken_on, taken_part)"
               " VALUES (%s, %s, %s, %s, %s, %s)")
        execute(ins, (self.emp, date(2099, 6, 6), "Full Day", date(2099, 6, 30), date(2099, 6, 10), "Full Day"))          # valid
        execute(ins, (self.emp, date(2099, 6, 7), "Full Day", date(2099, 6, 30), None, None))                              # unused, valid
        bad = [(date(2099, 6, 6), "Full Day", date(2099, 6, 29), None, None),                  # expiry is not month end
               (date(2099, 6, 6), "Full Day", date(2099, 6, 30), date(2099, 7, 2), "Full Day"),  # taken in a later month
               (date(2099, 6, 6), "Full Day", date(2099, 6, 30), date(2099, 6, 10), None),        # day without a part
               (date(2099, 6, 6), "Half Day", date(2099, 6, 30), date(2099, 6, 10), "Full Day")]  # half day taken as full day
        for args in bad:
            with self.assertRaises(Exception):
                execute(ins, (self.emp, *args))

    def test_support_duty_times_and_time_columns(self):
        sid = record_repo.create("support", self.emp, {"duty_date": date(2099, 6, 1), "start_time": time(11, 0),
                                                       "end_time": time(14, 0), "notes": None})
        row = record_repo.supports_between(date(2099, 6, 1), date(2099, 6, 1), self.emp)[0]
        self.assertEqual(calc.support_item(row)[1], ((660, 840),))                 # MySQL TIME values are read correctly
        with self.assertRaises(Exception):
            record_repo.create("support", self.emp, {"duty_date": date(2099, 6, 1), "start_time": time(14, 0),
                                                     "end_time": time(11, 0), "notes": None})
        self.assertIsNotNone(sid)

    def test_night_duty_with_rest_rows(self):
        night = {"duty_date": date(2099, 6, 3), "start_time": time(20, 0), "end_time": time(2, 0), "hours": Decimal("6.00"), "notes": None}
        rest = lambda d, h: {"rest_date": d, "rest_hours": Decimal(h), "original_rest_date": date(2099, 6, 4), "is_full_day": Decimal(h) >= 8}
        nid = record_repo.create_night(self.emp, night, [rest(date(2099, 6, 4), "6")])
        rows = record_repo.rests_between(date(2099, 6, 1), date(2099, 6, 30), self.emp)
        self.assertEqual([(r["rest_date"], r["rest_hours"]) for r in rows], [(date(2099, 6, 4), Decimal("6.00"))])
        record_repo.update_night(nid, self.emp, night, [rest(date(2099, 6, 4), "8"), rest(date(2099, 6, 5), "2")])
        live = record_repo.rests_between(date(2099, 6, 1), date(2099, 6, 30), self.emp)
        self.assertEqual(sorted(float(r["rest_hours"]) for r in live), [2.0, 8.0])
        self.assertEqual(len(record_repo.rests_for_employee(self.emp)), 3)            # the replaced row is kept as Cancelled
        record_repo.cancel("night", nid)
        self.assertEqual(record_repo.rests_between(date(2099, 6, 1), date(2099, 6, 30), self.emp), [])
        self.assertEqual(record_repo.nights_between(date(2099, 6, 1), date(2099, 6, 30), self.emp), [])

    def test_rest_rows_validated_by_database(self):
        nid = record_repo.create_night(self.emp, {"duty_date": date(2099, 6, 3), "start_time": time(20, 0), "end_time": time(2, 0),
                                                  "hours": Decimal("6.00"), "notes": None}, [])
        ins = ("INSERT INTO rest_adjustments (night_duty_id, employee_id, rest_date, rest_hours, original_rest_date)"
               " VALUES (%s, %s, %s, %s, %s)")
        with self.assertRaises(Exception):                 # more than 8 hours in one row
            execute(ins, (nid, self.emp, date(2099, 6, 4), 9, date(2099, 6, 4)))
        with self.assertRaises(Exception):                 # rest before the intended date
            execute(ins, (nid, self.emp, date(2099, 6, 3), 4, date(2099, 6, 4)))


if __name__ == "__main__":
    unittest.main()
