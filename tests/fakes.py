"""In-memory stand-ins for the database layer, used by the automated tests (no MySQL needed)."""
from datetime import datetime

from app import clock

from werkzeug.security import generate_password_hash

from app.repositories.connection import DuplicateError

PASSWORD = "Secret123!"


class FakeAdminRepo:
    def get_by_email(self, email):
        if email == "owner@example.com":
            return {"id": 1, "email": email, "password_hash": generate_password_hash(PASSWORD)}


class FakeEmployeeRepo:
    def __init__(self):
        self.rows, self.next_id = {}, 1

    def list_employees(self, status="all", query=""):
        out = [r for r in self.rows.values()
               if status == "all" or (status == "active") == bool(r["is_active"])]
        if query:
            q = query.lower()
            out = [r for r in out if q in r["full_name"].lower() or q in r["employee_code"].lower() or q in r["email"].lower()]
        return sorted(out, key=lambda r: r["full_name"])

    def get(self, i):
        return self.rows.get(i)

    def code_exists(self, code, exclude_id=None):
        return any(r["employee_code"].lower() == code.lower() and r["id"] != exclude_id for r in self.rows.values())

    def email_exists(self, email, exclude_id=None):
        return any(r["email"].lower() == email.lower() and r["id"] != exclude_id for r in self.rows.values())

    def create(self, d):
        if self.code_exists(d["employee_code"]) or self.email_exists(d["email"]):
            raise DuplicateError()
        i = self.next_id
        self.next_id += 1
        self.rows[i] = {"id": i, "is_active": 1, **d}
        return i

    def update(self, i, d):
        self.rows[i].update(d)

    def set_active(self, i, active):
        self.rows[i]["is_active"] = 1 if active else 0



PRIORITY_ORDER = {"SEV-3": 0, "High": 1, "Medium": 2, "Low": 3}


class FakeProjectRepo:
    def __init__(self):
        self.rows, self.next_id = {}, 1

    def list_projects(self, status="all", query=""):
        return [dict(r, task_count=0, open_count=0) for r in self.rows.values()
                if status == "all" or r["status"] == status]

    def get(self, i):
        return self.rows.get(i)

    def code_exists(self, code, exclude_id=None):
        return any(r["project_code"].lower() == code.lower() and r["id"] != exclude_id for r in self.rows.values())

    def create(self, d):
        if self.code_exists(d["project_code"]):
            raise DuplicateError()
        i = self.next_id
        self.next_id += 1
        self.rows[i] = {"id": i, "status": "Active", **d}
        return i

    def update(self, i, d):
        self.rows[i].update(d)

    def set_status(self, i, status):
        self.rows[i]["status"] = status


class FakeTaskRepo:
    def __init__(self, projects):
        self.projects, self.rows, self.dues, self.hist, self.next_id = projects, {}, {}, {}, 1
        self.now = datetime(2026, 12, 16, 10, 0)

    def _join(self, t):
        p = self.projects.rows[t["project_id"]]
        return {**t, "project_code": p["project_code"], "project_name": p["name"], "project_status": p["status"]}

    def list_tasks(self, project_id=None, status=None, priority=None, query=""):
        out = [t for t in self.rows.values()
               if (not project_id or t["project_id"] == project_id) and (not status or t["status"] == status)
               and (not priority or t["priority"] == priority) and (not query or query.lower() in t["title"].lower())]
        out.sort(key=lambda t: (PRIORITY_ORDER[t["priority"]], t["due_date"], t["id"]))
        return [self._join(t) for t in out]

    def get(self, i):
        return self._join(self.rows[i]) if i in self.rows else None

    def create_task(self, d):
        i = self.next_id
        self.next_id += 1
        number = 1 + max([t["task_number"] for t in self.rows.values() if t["project_id"] == d["project_id"]] or [0])
        self.rows[i] = {"id": i, "task_number": number, "status": "Not Started", "blocked_reason": None,
                        "completed_at": None, **d}
        self.dues[i] = [{"due_date": d["due_date"], "changed_on": self.now, "reason": None}]
        self.hist[i] = [{"old_status": None, "new_status": "Not Started", "reason": "Task created",
                         "source": "Admin", "changed_on": self.now}]
        return i

    def update_task(self, i, d):
        self.rows[i].update({k: d[k] for k in ("title", "description", "priority", "start_date", "estimated_hours")})

    def change_status(self, i, old, new, reason, source):
        t = self.rows[i]
        t["status"], t["blocked_reason"] = new, (reason if new == "Blocked" else None)
        t["completed_at"] = self.now if new == "Completed" else None
        self.hist[i].append({"old_status": old, "new_status": new, "reason": reason, "source": source, "changed_on": self.now})

    def change_due_date(self, i, new_due, reason):
        self.rows[i]["due_date"] = new_due
        self.dues[i].append({"due_date": new_due, "changed_on": self.now, "reason": reason})

    def due_dates(self, i):
        return self.dues[i]

    def history(self, i):
        return self.hist[i]

    def auto_start(self, today):
        n = 0
        for i, t in self.rows.items():
            if (t["status"] == "Not Started" and t["start_date"] <= today
                    and self.projects.rows[t["project_id"]]["status"] == "Active"):
                self.change_status(i, "Not Started", "In Progress", "Start date reached", "System")
                n += 1
        return n

    def status_counts(self):
        out = {}
        for t in self.rows.values():
            out[t["status"]] = out.get(t["status"], 0) + 1
        return out

    def overdue_count(self, today):
        return sum(1 for t in self.rows.values() if t["status"] != "Completed" and t["due_date"] < today)


class FakeHolidayRepo:
    def __init__(self):
        self.rows, self.next_id = {}, 1

    def list_all(self):
        return sorted(self.rows.values(), key=lambda r: r["holiday_date"])

    def get(self, i):
        return self.rows.get(i)

    def date_exists(self, day, exclude_id=None):
        return any(r["holiday_date"] == day and r["id"] != exclude_id for r in self.rows.values())

    def create(self, day, name):
        if self.date_exists(day):
            raise DuplicateError()
        i = self.next_id
        self.next_id += 1
        self.rows[i] = {"id": i, "holiday_date": day, "name": name}
        return i

    def update(self, i, day, name):
        self.rows[i].update(holiday_date=day, name=name)

    def delete(self, i):
        self.rows.pop(i, None)

    def dates_between(self, start, end):
        return {r["holiday_date"] for r in self.rows.values() if start <= r["holiday_date"] <= end}


class FakeRecordRepo:
    DATE_COL = {"leave": "leave_date", "comp_off": "worked_date", "support": "duty_date", "night": "duty_date"}

    def __init__(self):
        self.t = {k: {} for k in self.DATE_COL}
        self.rests, self.next_id = {}, 1

    def _id(self):
        i = self.next_id
        self.next_id += 1
        return i

    def list_for_employee(self, kind, employee_id):
        rows = [r for r in self.t[kind].values() if r["employee_id"] == employee_id]
        return sorted(rows, key=lambda r: (r[self.DATE_COL[kind]], r["id"]), reverse=True)

    def get(self, kind, i):
        return self.t[kind].get(i)

    def create(self, kind, employee_id, d):
        i = self._id()
        self.t[kind][i] = {"id": i, "employee_id": employee_id, "status": "Active", **d}
        return i

    def update(self, kind, i, d):
        self.t[kind][i].update(d)

    def cancel(self, kind, i):
        if kind == "night":
            return self.cancel_night(i)
        self.t[kind][i]["status"] = "Cancelled"

    def _add_rests(self, night_id, employee_id, rests):
        for r in rests:
            i = self._id()
            self.rests[i] = {"id": i, "night_duty_id": night_id, "employee_id": employee_id, "status": "Scheduled", **r}

    def _cancel_rests(self, night_id):
        for r in self.rests.values():
            if r["night_duty_id"] == night_id and r["status"] == "Scheduled":
                r["status"] = "Cancelled"

    def create_night(self, employee_id, d, rests):
        i = self.create("night", employee_id, d)
        self._add_rests(i, employee_id, rests)
        return i

    def update_night(self, i, employee_id, d, rests):
        self.t["night"][i].update(d)
        self._cancel_rests(i)
        self._add_rests(i, employee_id, rests)

    def cancel_night(self, i):
        self.t["night"][i]["status"] = "Cancelled"
        self._cancel_rests(i)

    def rests_for_employee(self, employee_id):
        return sorted([r for r in self.rests.values() if r["employee_id"] == employee_id], key=lambda r: r["rest_date"], reverse=True)

    def _between(self, kind, col, start, end, employee_id):
        return [r for r in self.t[kind].values() if r["status"] == "Active" and r[col] is not None
                and start <= r[col] <= end and (not employee_id or r["employee_id"] == employee_id)]

    def leaves_between(self, s, e, employee_id=None):
        return self._between("leave", "leave_date", s, e, employee_id)

    def comp_offs_between(self, s, e, employee_id=None):
        return self._between("comp_off", "taken_on", s, e, employee_id)

    def supports_between(self, s, e, employee_id=None):
        return self._between("support", "duty_date", s, e, employee_id)

    def nights_between(self, s, e, employee_id=None):
        return self._between("night", "duty_date", s, e, employee_id)

    def rests_between(self, s, e, employee_id=None):
        return [r for r in self.rests.values() if r["status"] == "Scheduled" and s <= r["rest_date"] <= e
                and (not employee_id or r["employee_id"] == employee_id)]

    def expiring_comp_offs(self, start, end):
        return []


class FakeAssignmentRepo:
    def __init__(self, tasks, employees):
        self.tasks, self.employees, self.rows = tasks, employees, []

    def for_task(self, task_id):
        out = []
        for r in self.rows:
            if r["task_id"] == task_id:
                e = self.employees.get(r["employee_id"])
                out.append({**r, "assignment_id": r.get("assignment_id", len(out) + 1),
                            "employee_code": e["employee_code"], "full_name": e["full_name"],
                            "is_active": e["is_active"]})
        return out

    def open_work(self):
        out = []
        for r in self.rows:
            t = self.tasks.get(r["task_id"])
            if r["removed_on"] is None and t["status"] != "Completed" and t["project_status"] == "Active":
                out.append({**{k: t[k] for k in ("task_number", "title", "priority", "status", "start_date", "due_date",
                                                 "project_code")}, "task_id": t["id"], "employee_id": r["employee_id"]})
        return out

    def add(self, task_id, employee_ids, reason, hours_by_employee=None,
            schedule_by_employee=None):
        hours_by_employee = hours_by_employee or {}
        schedule_by_employee = schedule_by_employee or {}
        for i in employee_ids:
            schedule = schedule_by_employee.get(i)
            self.rows.append({"task_id": task_id, "employee_id": i, "assigned_on": self.tasks.now,
                              "assigned_hours": None if schedule else hours_by_employee.get(i),
                              "assign_reason": reason, "removed_on": None, "remove_reason": None,
                              "schedule": schedule or {}, "assignment_id": len(self.rows) + 1})

    def remove(self, task_id, employee_id, reason):
        for r in self.rows:
            if (r["task_id"], r["employee_id"], r["removed_on"]) == (task_id, employee_id, None):
                r.update(removed_on=self.tasks.now, remove_reason=reason)

    def set_hours(self, task_id, employee_id, hours):
        for r in self.rows:
            if (r["task_id"], r["employee_id"], r["removed_on"]) == (task_id, employee_id, None):
                r["assigned_hours"] = hours

    def set_schedule(self, task_id, employee_id, schedule):
        for r in self.rows:
            if (r["task_id"], r["employee_id"], r["removed_on"]) == (task_id, employee_id, None):
                r["schedule"] = schedule
                r["assigned_hours"] = None

    def hours_for_range(self, start, end):
        out = []
        for r in self.rows:
            t = self.tasks.get(r["task_id"])
            effective_due = max(t["due_date"], clock.today())
            if (r["removed_on"] is None and t["status"] not in ("Blocked", "Completed")
                    and t["project_status"] == "Active"
                    and t["start_date"] <= end and effective_due >= start):
                schedule = r.get("schedule", {})
                if schedule:
                    for work_date, hours in schedule.items():
                        if start <= work_date <= end:
                            out.append({"employee_id": r["employee_id"], "assigned_hours": hours,
                                        "work_date": work_date, "task_id": r["task_id"],
                                        "start_date": work_date, "due_date": work_date})
                elif r.get("assigned_hours") is not None:
                    out.append({"employee_id": r["employee_id"], "assigned_hours": r["assigned_hours"],
                                "work_date": None, "task_id": r["task_id"],
                                "start_date": t["start_date"], "due_date": effective_due})
        return out

    def schedule_for_task(self, task_id):
        out = {}
        for r in self.rows:
            if r["task_id"] == task_id and r["removed_on"] is None and r.get("schedule"):
                out[r["employee_id"]] = r["schedule"]
        return out

    def handover(self, employee_id, moves, reason):
        for task_id, new_id, already in moves:
            self.remove(task_id, employee_id, reason)
            if not already:
                self.add(task_id, [new_id], reason, {new_id: 8})
        self.employees.set_active(employee_id, False)


class EmptyAssignmentRepo:
    def hours_for_range(self, start, end):
        return []

    def schedule_for_task(self, task_id):
        return {}


class FakeAlertRepo:
    def __init__(self):
        self.rows, self.next_id = [], 1

    def add(self, alert_type, dedupe_key, message, task_id=None, employee_id=None):
        if any(r["dedupe_key"] == dedupe_key for r in self.rows):
            return 0
        self.rows.append({"id": self.next_id, "alert_type": alert_type, "dedupe_key": dedupe_key,
                          "task_id": task_id, "employee_id": employee_id, "message": message,
                          "created_at": datetime(2026, 12, 16, 10, 0), "read_on": None})
        self.next_id += 1
        return 1

    def unread(self):
        return [r for r in self.rows if r["read_on"] is None]

    def unread_count(self):
        return len(self.unread())

    def mark_read(self, alert_id):
        for r in self.rows:
            if r["id"] == alert_id:
                r["read_on"] = datetime(2026, 12, 16, 10, 1)
