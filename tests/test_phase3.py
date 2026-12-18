"""Phase 3 logic tests (availability). In-memory data, so MySQL is NOT needed.
Run from the project folder:  python -m unittest discover -s tests -v"""
import re
import unittest
from datetime import date, time, timedelta
from decimal import Decimal

from app import create_app
from app.config import Config
from app.services import availability_calc as calc
from app.services import availability_service, holiday_service, record_service
from tests.fakes import PASSWORD, EmptyAssignmentRepo, FakeHolidayRepo, FakeRecordRepo
from tests.test_phase2 import Base

D = date  # 2026-12-21 is a Monday


class CalcTests(unittest.TestCase):
    def lost(self, *items):
        return calc.day_result(list(items))["lost"] / 60

    def test_leave_types(self):
        self.assertEqual(self.lost(calc.leave_item({"leave_type": "Full Day"})), 8)
        self.assertEqual(self.lost(calc.leave_item({"leave_type": "First Half"})), 4)
        self.assertEqual(self.lost(calc.leave_item({"leave_type": "Second Half"})), 4)
        both = calc.day_result([calc.leave_item({"leave_type": "First Half"}), calc.leave_item({"leave_type": "Second Half"})])
        self.assertTrue(both["full_off"])

    def test_support_overlap_with_office_hours(self):
        sup = lambda a, b: calc.support_item({"start_time": time(*a), "end_time": time(*b)})
        self.assertEqual(self.lost(sup((11, 0), (14, 0))), 3)
        self.assertEqual(self.lost(sup((13, 0), (17, 0))), 3)      # the 14:00-15:00 break is not counted
        self.assertEqual(self.lost(sup((18, 0), (21, 0))), 1)      # only 18:00-19:00 is inside office hours

    def test_overlap_counted_once_documented_example(self):
        r = calc.day_result([calc.leave_item({"leave_type": "First Half"}),
                             calc.support_item({"start_time": time(13, 0), "end_time": time(17, 0)})])
        self.assertEqual((r["lost"], r["remaining"]), (360, 120))   # 6 hours lost, 2 hours left (not 7 and 1)

    def test_identical_records_counted_once(self):
        leave = calc.leave_item({"leave_type": "First Half"})
        self.assertEqual(self.lost(leave, leave), 4)

    def test_rest_taken_from_start_of_day_skipping_break(self):
        rest = lambda h: calc.rest_item({"rest_hours": Decimal(h)})
        self.assertEqual(calc.rest_intervals(3), [(600, 780)])
        self.assertEqual(calc.rest_intervals(5), [(600, 840), (900, 960)])
        self.assertTrue(calc.day_result([rest(8)])["full_off"])

    def test_mysql_timedelta_is_accepted(self):
        self.assertEqual(calc.to_minutes(timedelta(hours=11, minutes=30)), 690)


class Base3(Base):
    def setUp(self):
        super().setUp()
        self.holidays, self.records = FakeHolidayRepo(), FakeRecordRepo()
        holiday_service.repo = record_service.holiday_repo = availability_service.holiday_repo = self.holidays
        record_service.repo = availability_service.repo = self.records
        availability_service.assignment_repo = EmptyAssignmentRepo()
        from app.services import employee_service
        for i, (code, name, active) in enumerate([("EMP001", "Asha", 1), ("EMP002", "Ravi", 1), ("EMP003", "Meera", 0)], 1):
            employee_service.repo.rows[i] = {"id": i, "employee_code": code, "full_name": name, "email": f"{name}@x.com",
                                             "designation": None, "joining_date": None, "is_active": active}

    def add(self, kind, emp, **form):
        rid, _, errors, warn = record_service.create(kind, emp, form, True)
        self.assertFalse(errors, errors)
        return rid

    def leave(self, emp, day, kind="Full Day"):
        return self.add("leave", emp, leave_date=day, leave_type=kind)


class ValidationTests(Base3):
    def check(self, kind, **form):
        return record_service.validate(kind, form)[1]

    def test_leave(self):
        self.assertIn("leave_date", self.check("leave", leave_date="2026-12-19", leave_type="Full Day"))   # Saturday
        self.assertIn("leave_type", self.check("leave", leave_date="2026-12-21", leave_type="Part"))
        self.assertFalse(self.check("leave", leave_date="2026-12-21", leave_type="First Half"))
        self.holidays.create(D(2026, 12, 22), "Local holiday")
        self.assertIn("leave_date", self.check("leave", leave_date="2026-12-22", leave_type="Full Day"))

    def test_comp_off_rules(self):
        ok = dict(worked_date="2026-12-19", duration="Full Day", taken_on="2026-12-23")
        clean, err = record_service.validate("comp_off", ok)
        self.assertFalse(err)
        self.assertEqual((clean["expiry_date"], clean["taken_part"]), (D(2026, 12, 31), "Full Day"))
        self.assertIn("worked_date", self.check("comp_off", worked_date="2026-12-21", duration="Full Day"))   # a working day
        self.assertIn("taken_on", self.check("comp_off", **{**ok, "taken_on": "2027-01-04"}))                   # next month
        self.assertIn("taken_on", self.check("comp_off", **{**ok, "taken_on": "2026-12-26"}))                   # Saturday
        self.assertIn("taken_part", self.check("comp_off", **{**ok, "duration": "Half Day"}))
        self.assertFalse(self.check("comp_off", **{**ok, "duration": "Half Day", "taken_part": "Second Half"}))
        clean, err = record_service.validate("comp_off", {"worked_date": "2026-12-19", "duration": "Half Day", "taken_part": "First Half"})
        self.assertFalse(err)
        self.assertIsNone(clean["taken_on"] or clean["taken_part"])
        self.holidays.create(D(2026, 12, 23), "Holiday")                                                      # holiday worked
        self.assertFalse(self.check("comp_off", worked_date="2026-12-23", duration="Full Day"))

    def test_support(self):
        base = dict(duty_date="2026-12-21", start_time="11:00", end_time="14:00")
        self.assertFalse(self.check("support", **base))
        self.assertIn("duty_date", self.check("support", **{**base, "duty_date": "2026-12-20"}))
        self.assertIn("start_time", self.check("support", **{**base, "start_time": "20:00", "end_time": "22:00"}))
        self.assertIn("end_time", self.check("support", **{**base, "end_time": "10:00"}))

    def test_night(self):
        night = lambda a, b: record_service.validate("night", {"duty_date": "2026-12-21", "start_time": a, "end_time": b})
        clean, err = night("20:00", "02:00")
        self.assertFalse(err)
        self.assertEqual(clean["hours"], Decimal("6.00"))
        self.assertEqual(night("19:00", "10:00")[0]["hours"], Decimal("15.00"))
        self.assertEqual(night("02:00", "06:00")[0]["hours"], Decimal("4.00"))
        self.assertIn("start_time", night("10:00", "12:00")[1])
        self.assertIn("start_time", night("18:00", "22:00")[1])
        self.assertIn("start_time", night("22:00", "11:00")[1])
        self.assertIn("end_time", night("22:00", "22:00")[1])


class RestPlanTests(Base3):
    def plan(self, duty, hours):
        return [(r["rest_date"], float(r["rest_hours"]), r["is_full_day"]) for r in record_service.plan_rest(duty, Decimal(hours))]

    def test_next_day_when_working(self):
        self.assertEqual(self.plan(D(2026, 12, 17), 4), [(D(2026, 12, 18), 4.0, False)])      # Thursday to Friday

    def test_friday_moves_to_monday(self):
        rows = record_service.plan_rest(D(2026, 12, 18), Decimal(4))
        self.assertEqual((rows[0]["rest_date"], rows[0]["original_rest_date"]), (D(2026, 12, 21), D(2026, 12, 19)))

    def test_holiday_skipped(self):
        self.holidays.create(D(2026, 12, 21), "Holiday")
        self.assertEqual(self.plan(D(2026, 12, 18), 3)[0][0], D(2026, 12, 22))

    def test_eight_hours_is_a_full_day(self):
        self.assertEqual(self.plan(D(2026, 12, 21), 8), [(D(2026, 12, 22), 8.0, True)])

    def test_more_than_eight_hours_carries_over(self):
        self.assertEqual(self.plan(D(2026, 12, 24), 10), [(D(2026, 12, 25), 8.0, True), (D(2026, 12, 28), 2.0, False)])

    def test_decimal_hours(self):
        self.assertEqual(self.plan(D(2026, 12, 21), "2.5"), [(D(2026, 12, 22), 2.5, False)])


class RecordFlowTests(Base3):
    def test_overlap_warns_and_needs_confirmation(self):
        self.leave(1, "2026-12-21", "First Half")
        form = dict(duty_date="2026-12-21", start_time="13:00", end_time="17:00")
        rid, _, errors, warn = record_service.create("support", 1, form, False)
        self.assertEqual((rid, errors), (None, {}))
        self.assertIn("counted once", warn[0])
        self.assertEqual(self.records.t["support"], {})
        rid, _, _, warn = record_service.create("support", 1, form, True)
        self.assertIsNotNone(rid)

    def test_no_warning_for_other_employee_or_other_time(self):
        self.leave(1, "2026-12-21", "First Half")
        _, _, _, other_emp = record_service.create("support", 2, dict(duty_date="2026-12-21", start_time="11:00", end_time="13:00"))
        self.assertEqual(other_emp, [])                      # a different employee has no clash
        _, _, _, warn = record_service.create("support", 1, dict(duty_date="2026-12-21", start_time="15:00", end_time="17:00"))
        self.assertEqual(warn, [])

    def test_night_overlap_warning(self):
        self.add("night", 1, duty_date="2026-12-21", start_time="20:00", end_time="02:00")
        _, _, _, warn = record_service.create("night", 1, dict(duty_date="2026-12-21", start_time="23:00", end_time="03:00"))
        self.assertIn("night duty", warn[0])

    def test_night_duty_creates_rest_and_cancel_removes_it(self):
        nid = self.add("night", 1, duty_date="2026-12-21", start_time="20:00", end_time="02:00")   # 6 hours
        rests = [r for r in self.records.rests.values() if r["night_duty_id"] == nid]
        self.assertEqual([(r["rest_date"], float(r["rest_hours"])) for r in rests], [(D(2026, 12, 22), 6.0)])
        record_service.cancel("night", nid)
        self.assertTrue(all(r["status"] == "Cancelled" for r in self.records.rests.values()))
        self.assertEqual(self.records.t["night"][nid]["status"], "Cancelled")

    def test_edit_night_duty_replaces_rest_rows(self):
        nid = self.add("night", 1, duty_date="2026-12-21", start_time="20:00", end_time="02:00")
        record = record_service.get("night", nid)
        ok, _, errors, _ = record_service.update("night", record, dict(duty_date="2026-12-21", start_time="19:00", end_time="05:00"), True)   # 10 hours
        self.assertTrue(ok, errors)
        live = [r for r in self.records.rests.values() if r["status"] == "Scheduled"]
        self.assertEqual(sorted((r["rest_date"], float(r["rest_hours"])) for r in live), [(D(2026, 12, 22), 8.0), (D(2026, 12, 23), 2.0)])
        self.assertEqual(len(self.records.rests), 3)                                              # old row kept as Cancelled

    def test_edit_leave_does_not_warn_about_itself(self):
        rid = self.leave(1, "2026-12-21", "First Half")
        ok, _, _, warn = record_service.update("leave", record_service.get("leave", rid), dict(leave_date="2026-12-21", leave_type="First Half"))
        self.assertTrue(ok)
        self.assertEqual(warn, [])

    def test_comp_off_states(self):
        rid = self.add("comp_off", 1, worked_date="2026-12-19", duration="Full Day")
        rows = record_service.employee_records(1)["comp_off"]
        self.assertEqual(rows[0]["state"], "Unused")
        self.today = D(2027, 1, 2)
        self.assertEqual(record_service.employee_records(1)["comp_off"][0]["state"], "Expired")
        self.today = D(2026, 12, 20)
        self.records.t["comp_off"][rid]["taken_on"] = D(2026, 12, 23)
        self.assertEqual(record_service.employee_records(1)["comp_off"][0]["state"], "Taken")


class AvailabilityTests(Base3):
    START, END = D(2026, 12, 21), D(2026, 12, 25)          # Monday to Friday; Friday is a holiday below

    def setUp(self):
        super().setUp()
        self.holidays.create(D(2026, 12, 25), "Christmas")

    def result(self, emp_name="Asha", start=None, end=None):
        res = availability_service.compute(start or self.START, end or self.END)
        return next(r for r in res if r["employee"]["full_name"] == emp_name)

    def test_working_days_exclude_weekends_and_holidays(self):
        r = self.result(start=D(2026, 12, 21), end=D(2026, 12, 27))
        self.assertEqual((r["working_days"], r["status"], r["left_hours"]), (4, "Available", 32))
        r = self.result(start=D(2026, 12, 19), end=D(2026, 12, 20))
        self.assertEqual(r["status"], "No working days")

    def test_inactive_employee_not_listed(self):
        self.assertEqual([r["employee"]["full_name"] for r in availability_service.compute(self.START, self.END)], ["Asha", "Ravi"])

    def test_full_day_leave_makes_partly_available(self):
        self.leave(1, "2026-12-22")
        r = self.result()
        self.assertEqual((r["status"], r["full_off_dates"], r["lost_hours"]), ("Partly available", [D(2026, 12, 22)], 8))

    def test_half_day_leave_does_not_exclude(self):
        self.leave(1, "2026-12-22", "First Half")
        r = self.result()
        self.assertEqual((r["status"], r["lost_hours"], r["full_off_dates"]), ("Available", 4, []))

    def test_all_days_off_is_unavailable(self):
        for d in ("2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24"):
            self.leave(1, d)
        self.assertEqual(self.result()["status"], "Unavailable")

    def test_two_halves_make_a_full_day_off(self):
        self.leave(1, "2026-12-22", "First Half")
        self.leave(1, "2026-12-22", "Second Half")
        self.assertEqual(self.result()["full_off_dates"], [D(2026, 12, 22)])

    def test_documented_overlap_example(self):
        self.leave(1, "2026-12-21", "First Half")
        self.add("support", 1, duty_date="2026-12-21", start_time="13:00", end_time="17:00")
        day = self.result(start=D(2026, 12, 21), end=D(2026, 12, 21))["days"][0]
        self.assertEqual((day["lost"] / 60, day["remaining"] / 60), (6, 2))

    def test_comp_off_taken_and_rest_reduce_availability(self):
        self.add("comp_off", 1, worked_date="2026-12-19", duration="Full Day", taken_on="2026-12-23")
        self.add("night", 1, duty_date="2026-12-23", start_time="20:00", end_time="02:00")       # 6 h rest on Thursday 12-24
        r = self.result()
        self.assertEqual(r["full_off_dates"], [D(2026, 12, 23)])
        self.assertEqual(r["lost_hours"], 8 + 6)

    def test_unused_comp_off_does_not_reduce_availability(self):
        self.add("comp_off", 1, worked_date="2026-12-19", duration="Full Day")
        self.assertEqual(self.result()["lost_hours"], 0)

    def test_cancelled_records_do_not_count(self):
        rid = self.leave(1, "2026-12-22")
        record_service.cancel("leave", rid)
        self.assertEqual(self.result()["status"], "Available")

    def test_available_listed_before_partly_available(self):
        self.leave(1, "2026-12-22")
        names = [r["employee"]["full_name"] for r in availability_service.compute(self.START, self.END)]
        self.assertEqual(names, ["Ravi", "Asha"])

    def test_parse_range(self):
        default = D(2026, 12, 16)
        self.assertEqual(availability_service.parse_range("", "", default), (default, default, None))
        self.assertIsNotNone(availability_service.parse_range("2026-12-22", "2026-12-21", default)[2])
        self.assertIsNotNone(availability_service.parse_range("2026-01-01", "2026-12-31", default)[2])
        self.assertIsNotNone(availability_service.parse_range("bad", "2026-12-31", default)[2])
        self.assertIsNone(availability_service.parse_range("2026-12-21", "2026-12-25", default)[2])


class HolidayTests(Base3):
    def test_add_edit_delete_and_duplicate(self):
        _, err = holiday_service.create({"holiday_date": "2026-12-25", "name": "Christmas"})
        self.assertFalse(err)
        self.assertIn("holiday_date", holiday_service.create({"holiday_date": "2026-12-25", "name": "Again"})[1])
        self.assertIn("name", holiday_service.create({"holiday_date": "2026-12-26", "name": ""})[1])
        self.assertIn("holiday_date", holiday_service.create({"holiday_date": "xx", "name": "A"})[1])
        hid = holiday_service.list_all()[0]["id"]
        self.assertFalse(holiday_service.update(hid, {"holiday_date": "2026-12-25", "name": "Xmas"})[1])
        holiday_service.delete(hid)
        self.assertEqual(holiday_service.list_all(), [])


class RouteTests3(Base3):
    def setUp(self):
        super().setUp()
        self.c = create_app(Config).test_client()

    def token(self, url="/login"):
        return re.search(r'name="csrf_token" value="([^"]+)"', self.c.get(url).get_data(as_text=True)).group(1)

    def login(self):
        self.c.post("/login", data={"email": "owner@example.com", "password": PASSWORD, "csrf_token": self.token()})

    def test_pages_require_login(self):
        for url in ("/holidays/", "/availability/", "/availability/employee/1", "/employees/1/records",
                    "/employees/1/records/leave/new", "/records/leave/1/edit"):
            r = self.c.get(url)
            self.assertEqual(r.status_code, 302, url)
            self.assertIn("/login", r.headers["Location"])

    def test_holiday_and_leave_flow_with_overlap_warning(self):
        self.login()
        r = self.c.post("/holidays/", data={"holiday_date": "2026-12-25", "name": "Christmas", "csrf_token": self.token("/holidays/")})
        self.assertEqual(r.status_code, 302)
        url = "/employees/1/records/leave/new"
        r = self.c.post(url, data={"leave_date": "2026-12-21", "leave_type": "First Half", "csrf_token": self.token(url)})
        self.assertEqual(r.status_code, 302)
        url = "/employees/1/records/support/new"
        data = {"duty_date": "2026-12-21", "start_time": "13:00", "end_time": "17:00", "csrf_token": self.token(url)}
        page = self.c.post(url, data=data).get_data(as_text=True)
        self.assertIn("counted once", page)
        self.assertIn("Save Anyway", page)
        r = self.c.post(url, data={**data, "confirm_overlap": "1"})
        self.assertEqual(r.status_code, 302)
        avail = self.c.get("/availability/employee/1?start=2026-12-21&end=2026-12-21").get_data(as_text=True)
        self.assertIn("Available hours: 2.0", avail)
        self.assertIn("Leave (First Half); Support duty 13:00-17:00", avail)

    def test_availability_page_and_bad_range(self):
        self.login()
        self.assertIn("Asha", self.c.get("/availability/?start=2026-12-21&end=2026-12-25").get_data(as_text=True))
        self.assertIn("cannot be before", self.c.get("/availability/?start=2026-12-25&end=2026-12-21").get_data(as_text=True))

    def test_unknown_record_kind_and_missing_employee(self):
        self.login()
        self.assertEqual(self.c.get("/employees/1/records/bonus/new").status_code, 404)
        self.assertEqual(self.c.get("/employees/99/records").status_code, 404)

    def test_cancel_via_browser(self):
        self.login()
        rid = self.leave(1, "2026-12-22")
        r = self.c.post(f"/records/leave/{rid}/cancel", data={"csrf_token": self.token("/employees/1/records")})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.records.t["leave"][rid]["status"], "Cancelled")
        self.assertEqual(self.c.get(f"/records/leave/{rid}/edit").status_code, 302)       # cancelled records cannot be edited


if __name__ == "__main__":
    unittest.main()
