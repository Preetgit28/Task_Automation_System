# Task Automation System - Phases 1 to 4: Employees, Projects, Tasks, Availability and Assignment

Requirements: Windows 11, Python 3.10 or later, MySQL 8.0.16 or later.

## Setup (PowerShell, inside this folder)

1. Check Python:                       python --version
2. Create virtual environment:         python -m venv venv
3. Activate it:                        .\venv\Scripts\Activate.ps1
   (If blocked, run once:  Set-ExecutionPolicy -Scope CurrentUser RemoteSigned)
4. Install packages:                   pip install -r requirements.txt
5. Create or update the database (asks for your MySQL root password). Safe to run again: existing data is kept.
   If you already finished an earlier phase, run this step again to add the newest tables (Phase 4 adds task_assignments):
                                       cmd /c "mysql -u root -p < database\schema.sql"
   (If "mysql is not recognized", add MySQL's bin folder to PATH for this window:
    $env:Path += ";C:\Program Files\MySQL\MySQL Server 8.0\bin")
6. Create your settings file:          copy .env.example .env
   Open .env and set DB_PASSWORD and SECRET_KEY.
   To make a SECRET_KEY:               python -c "import secrets; print(secrets.token_hex(32))"
7. Create the Admin account (one time): python create_admin.py
8. Start the website:                  python run.py
9. Open:                               http://127.0.0.1:5000

## Automated tests

    python -m unittest discover -s tests -v

Expected: 115 tests run, 0 failures, 0 skipped (23 database tests are skipped only if MySQL is not reachable or steps 5-7 are not done).
The database tests create temporary records with the ID prefix ZZTEST and remove them.

## Manual checks in the browser

| No. | Check | Expected |
| --- | --- | --- |
| M1 | Open http://127.0.0.1:5000 while logged out | Redirected to the log-in page |
| M2 | Log in with a wrong password | "Invalid email or password." |
| M3 | Log in with the Admin email and password | Home page with employee counts |
| M4 | Add Employee with only Employee ID, Full Name and Email | Saved; shown in the list with "-" for designation and joining date |
| M5 | Add another employee with the same Employee ID | "This Employee ID already exists." |
| M6 | Add another employee with the same email | "This email already exists." |
| M7 | Edit an employee and save | List shows the change |
| M8 | Deactivate an employee | Disappears from Active, appears under Inactive and All |
| M9 | Activate the same employee | Returns to Active |
| M10 | Search by part of a name | Only matching employees shown |
| M11 | Log out, then press the browser Back button and refresh | Log-in page, not the data |

## Folder structure

app/routes (pages), app/services (rules), app/repositories (database), app/templates, app/static, database, tests.
Never share or upload the .env file.

## Phase 2 manual checks (Projects and Tasks)

| No. | Check | Expected |
| --- | --- | --- |
| P1 | Projects > Add Project with ID PRJ01, a name and a description | Saved; project page opens |
| P2 | Add another project with the same Project ID | "This Project ID already exists." |
| P3 | Open the project > Add Task | Form has title, description, priority, start date, due date, estimated hours; no "employees needed" field |
| P4 | Add a task with a start date later than the due date | Error shown |
| P5 | Add a task; open it | Task number PRJ01-T001; due-date list shows the original date |
| P6 | Add a task with a start date of today | After you log out and in again it shows In Progress, and history shows "System" |
| P7 | Set a task to Blocked without a reason | "A reason is required when a task is Blocked." |
| P8 | Set Blocked with a reason, then In Progress, then Completed | Each change appears in Status History |
| P9 | Set a Completed task back to In Progress | Allowed and recorded |
| P10 | On a task whose due date is more than 1 day away, look for the due-date form | Not shown; message says when it opens |
| P11 | On a task due tomorrow or earlier, change the due date with a reason | Saved; both dates appear in the Due Dates list |
| P12 | Create a task with a due date in the past | Shows an Overdue label, a "Due date passed" message, and counts on Home |
| P13 | Tasks page: filter by project, status, priority; tick "overdue only" | Lists match; SEV-3 tasks are first |
| P14 | Close a project, then try to change a task | Blocked with a message; Reopen Project restores it |

## Phase 3 manual checks (Availability)

Use two active employees (A and B). Dates below are examples: pick a Monday to Friday week without a holiday.

| No. | Check | Expected |
| --- | --- | --- |
| A1 | Holidays > add a holiday on a weekday of that week; add the same date again | Added; second one shows "A holiday already exists on this date." |
| A2 | Edit the holiday name; remove a spare holiday | Changed / removed |
| A3 | Employees > Availability Records (employee A) > Add Leave: full day on a working day | Saved |
| A4 | Add Leave on a Saturday or on the holiday | "This date is a weekend or holiday..." |
| A5 | Availability page, that week | A is Partly available with the leave date listed; B is Available; B is listed first |
| A6 | Add first-half leave for B on a working day, then check Availability | B stays Available with 4.0 hours lost |
| A7 | For A, add first-half leave and a support duty 13:00 to 17:00 on the same day | Warning "counted once"; Save Anyway works; Day by Day shows 6.0 lost and 2.0 left |
| A8 | Add Comp-off for a Saturday worked, taken on a working day in the same month | Saved; Day by Day shows a full day off |
| A9 | Add Comp-off with the day taken in the next month | Error: must be taken within the same month |
| A10 | Add Night Duty 20:00 to 02:00 on a Thursday | Saved with 6.0 hours; a 6-hour rest row appears for Friday |
| A11 | Add Night Duty on a Friday | The rest row is on the next Monday (or the next working day after a holiday) |
| A12 | Add Night Duty 19:00 to 10:00 plus 10:00 to 12:00 | The second is refused: outside office hours rule |
| A13 | Edit the night duty to 19:00 to 05:00 (10 hours) | Rest becomes 8 hours (full day) plus 2 hours on the next working day |
| A14 | Cancel a leave record and a night duty | They show Cancelled, and availability and rest rows are restored |

## Phase 4 manual checks (Assignment)

Use two or three active employees (A, B, C) and a task starting next Monday, due the same week.

| No. | Check | Expected |
| --- | --- | --- |
| R1 | Open a task with no one assigned | Recommended list; the first Available employee is ticked |
| R2 | Click Assign Selected | Employee appears under Assigned Employees and in Assignment History |
| R3 | Assign two more together | Both assigned |
| R4 | Set one task to In Progress, then open another task | That employee shows In Progress 1 and is listed after equally available colleagues with 0 |
| R5 | Give A full-day leave inside the task dates | A shows Partly available with the date |
| R6 | Remove an employee without a reason, then with one | Refused, then removed; reason kept in history |
| R7 | Give everyone leave on a task date | "No employee is Available" with the next free date |
| R8 | Same as R7 on a SEV-3 task while someone has a lower-priority task | That person is listed as someone who could be moved |
| R9 | Change the due date so it covers an assigned employee's leave | "Check the new dates" message |
| R10 | Deactivate an employee who has unfinished tasks | Replacement page; choose for one task only, then deactivate |
| R11 | Open the task left without a replacement | Employee marked "Inactive - replace" |
| R12 | Complete a task, or close its project | No assign or remove buttons |
