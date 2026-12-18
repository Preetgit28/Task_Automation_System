-- Task Automation System - Phase 1 schema (MySQL 8.0.16 or later)
-- Run with:  cmd /c "mysql -u root -p < database\schema.sql"
-- Safe to run more than once: existing tables and data are kept.
SET NAMES utf8mb4;
SET time_zone = '+05:30';
CREATE DATABASE IF NOT EXISTS Task_automation_system CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
USE Task_automation_system;

-- Exactly one Admin account is allowed (only_one is always 1 and must be unique).
CREATE TABLE IF NOT EXISTS admin (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  email VARCHAR(190) NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  only_one TINYINT NOT NULL DEFAULT 1,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_admin_email (email),
  UNIQUE KEY uq_admin_single (only_one),
  CONSTRAINT ck_admin_single CHECK (only_one = 1)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Employees are never deleted; is_active = 0 means deactivated.
CREATE TABLE IF NOT EXISTS employees (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  employee_code VARCHAR(20) NOT NULL,
  full_name VARCHAR(120) NOT NULL,
  email VARCHAR(190) NOT NULL,
  designation VARCHAR(100) NULL,
  joining_date DATE NULL,
  is_active TINYINT(1) NOT NULL DEFAULT 1,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_employees_code (employee_code),
  UNIQUE KEY uq_employees_email (email)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- ===== Phase 2: projects and tasks (safe to run again; existing data is kept) =====
CREATE TABLE IF NOT EXISTS projects (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  project_code VARCHAR(20) NOT NULL,
  name VARCHAR(150) NOT NULL,
  description TEXT NULL,
  status ENUM('Active','Closed') NOT NULL DEFAULT 'Active',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_projects_code (project_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS tasks (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  project_id BIGINT UNSIGNED NOT NULL,
  task_number INT UNSIGNED NOT NULL,
  title VARCHAR(200) NOT NULL,
  description TEXT NULL,
  priority ENUM('SEV-3','High','Medium','Low') NOT NULL DEFAULT 'Medium',
  start_date DATE NOT NULL,
  due_date DATE NOT NULL,
  estimated_hours DECIMAL(6,2) NULL,
  status ENUM('Not Started','In Progress','Blocked','Completed') NOT NULL DEFAULT 'Not Started',
  blocked_reason VARCHAR(500) NULL,
  completed_at DATETIME NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_tasks_number (project_id, task_number),
  KEY ix_tasks_status_due (status, due_date),
  CONSTRAINT fk_tasks_project FOREIGN KEY (project_id) REFERENCES projects(id),
  CONSTRAINT ck_tasks_dates CHECK (start_date <= due_date),
  CONSTRAINT ck_tasks_hours CHECK (estimated_hours IS NULL OR estimated_hours > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Every due date a task has had, in order (first row = original due date).
CREATE TABLE IF NOT EXISTS task_due_dates (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  task_id BIGINT UNSIGNED NOT NULL,
  due_date DATE NOT NULL,
  changed_on DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  reason VARCHAR(500) NULL,
  PRIMARY KEY (id),
  KEY ix_due_dates_task (task_id),
  CONSTRAINT fk_due_dates_task FOREIGN KEY (task_id) REFERENCES tasks(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- History of work: every status change, by Admin or by the system.
CREATE TABLE IF NOT EXISTS task_status_history (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  task_id BIGINT UNSIGNED NOT NULL,
  old_status VARCHAR(20) NULL,
  new_status VARCHAR(20) NOT NULL,
  reason VARCHAR(500) NULL,
  source ENUM('Admin','System') NOT NULL DEFAULT 'Admin',
  changed_on DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY ix_status_history_task (task_id),
  CONSTRAINT fk_status_history_task FOREIGN KEY (task_id) REFERENCES tasks(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- ===== Phase 3: availability (safe to run again; existing data is kept) =====
CREATE TABLE IF NOT EXISTS holidays (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  holiday_date DATE NOT NULL,
  name VARCHAR(120) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_holidays_date (holiday_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS leave_records (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  employee_id BIGINT UNSIGNED NOT NULL,
  leave_date DATE NOT NULL,
  leave_type ENUM('Full Day','First Half','Second Half') NOT NULL,
  reason VARCHAR(500) NULL,
  status ENUM('Active','Cancelled') NOT NULL DEFAULT 'Active',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY ix_leave_employee_date (employee_id, leave_date),
  CONSTRAINT fk_leave_employee FOREIGN KEY (employee_id) REFERENCES employees(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Earned by working on a weekend or holiday; must be taken within the same month (expiry_date = month end).
CREATE TABLE IF NOT EXISTS comp_off_records (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  employee_id BIGINT UNSIGNED NOT NULL,
  worked_date DATE NOT NULL,
  duration ENUM('Full Day','Half Day') NOT NULL,
  expiry_date DATE NOT NULL,
  taken_on DATE NULL,
  taken_part ENUM('Full Day','First Half','Second Half') NULL,
  status ENUM('Active','Cancelled') NOT NULL DEFAULT 'Active',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY ix_comp_employee_taken (employee_id, taken_on),
  CONSTRAINT fk_comp_employee FOREIGN KEY (employee_id) REFERENCES employees(id),
  CONSTRAINT ck_comp_expiry CHECK (expiry_date = LAST_DAY(worked_date)),
  CONSTRAINT ck_comp_window CHECK (taken_on IS NULL OR (taken_on >= worked_date AND taken_on <= expiry_date)),
  CONSTRAINT ck_comp_taken CHECK ((taken_on IS NULL) = (taken_part IS NULL)),
  CONSTRAINT ck_comp_part CHECK (taken_part IS NULL OR (duration = 'Full Day' AND taken_part = 'Full Day')
                                 OR (duration = 'Half Day' AND taken_part IN ('First Half','Second Half')))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS support_duties (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  employee_id BIGINT UNSIGNED NOT NULL,
  duty_date DATE NOT NULL,
  start_time TIME NOT NULL,
  end_time TIME NOT NULL,
  notes VARCHAR(500) NULL,
  status ENUM('Active','Cancelled') NOT NULL DEFAULT 'Active',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY ix_support_employee_date (employee_id, duty_date),
  CONSTRAINT fk_support_employee FOREIGN KEY (employee_id) REFERENCES employees(id),
  CONSTRAINT ck_support_times CHECK (end_time > start_time)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Night duty outside office hours; end_time may be on the next day. Rest is hour for hour (see rest_adjustments).
CREATE TABLE IF NOT EXISTS night_duties (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  employee_id BIGINT UNSIGNED NOT NULL,
  duty_date DATE NOT NULL,
  start_time TIME NOT NULL,
  end_time TIME NOT NULL,
  hours DECIMAL(5,2) NOT NULL,
  notes VARCHAR(500) NULL,
  status ENUM('Active','Cancelled') NOT NULL DEFAULT 'Active',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY ix_night_employee_date (employee_id, duty_date),
  CONSTRAINT fk_night_employee FOREIGN KEY (employee_id) REFERENCES employees(id),
  CONSTRAINT ck_night_hours CHECK (hours > 0 AND hours <= 24)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Rest days created from night duties. A change to a night duty cancels its old rows and adds new ones.
CREATE TABLE IF NOT EXISTS rest_adjustments (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  night_duty_id BIGINT UNSIGNED NOT NULL,
  employee_id BIGINT UNSIGNED NOT NULL,
  rest_date DATE NOT NULL,
  rest_hours DECIMAL(5,2) NOT NULL,
  original_rest_date DATE NOT NULL,
  is_full_day TINYINT(1) NOT NULL DEFAULT 0,
  status ENUM('Scheduled','Cancelled') NOT NULL DEFAULT 'Scheduled',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY ix_rest_employee_date (employee_id, rest_date),
  CONSTRAINT fk_rest_night FOREIGN KEY (night_duty_id) REFERENCES night_duties(id),
  CONSTRAINT fk_rest_employee FOREIGN KEY (employee_id) REFERENCES employees(id),
  CONSTRAINT ck_rest_hours CHECK (rest_hours > 0 AND rest_hours <= 8),
  CONSTRAINT ck_rest_date CHECK (rest_date >= original_rest_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- ===== Phase 4: assignment (safe to run again; existing data is kept) =====
-- Rows are never deleted: removing an employee fills removed_on, so the history is kept.
CREATE TABLE IF NOT EXISTS task_assignments (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  task_id BIGINT UNSIGNED NOT NULL,
  employee_id BIGINT UNSIGNED NOT NULL,
  assigned_on DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  assign_reason VARCHAR(500) NULL,
  removed_on DATETIME NULL,
  remove_reason VARCHAR(500) NULL,
  -- 1 while assigned, NULL once removed: allows only one current assignment per task and employee.
  is_current TINYINT AS (IF(removed_on IS NULL, 1, NULL)) STORED,
  PRIMARY KEY (id),
  UNIQUE KEY uq_assignment_current (task_id, employee_id, is_current),
  KEY ix_assignment_employee (employee_id, removed_on),
  CONSTRAINT fk_assignment_task FOREIGN KEY (task_id) REFERENCES tasks(id),
  CONSTRAINT fk_assignment_employee FOREIGN KEY (employee_id) REFERENCES employees(id),
  CONSTRAINT ck_assignment_reason CHECK (removed_on IS NULL OR remove_reason IS NOT NULL)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Date-by-date hours for a task assignment. Existing assignments use assigned_hours
-- as a fallback; new assignments store one row per working date.
CREATE TABLE IF NOT EXISTS task_assignment_hours (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  assignment_id BIGINT UNSIGNED NOT NULL,
  work_date DATE NOT NULL,
  assigned_hours DECIMAL(4,2) NOT NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_assignment_date (assignment_id, work_date),
  KEY ix_assignment_hours_date (work_date),
  CONSTRAINT fk_assignment_hours_assignment FOREIGN KEY (assignment_id)
    REFERENCES task_assignments(id),
  CONSTRAINT ck_assignment_hours_day CHECK (assigned_hours >= 0 AND assigned_hours <= 8)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- ===== Phase 4.1: working hours, alerts and automation (safe to run again) =====
-- assigned_hours is nullable so existing assignments remain visible as "Hours not set".
DROP PROCEDURE IF EXISTS phase4_1_migrate;
DELIMITER //
CREATE PROCEDURE phase4_1_migrate()
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'task_assignments' AND COLUMN_NAME = 'assigned_hours'
  ) THEN
    ALTER TABLE task_assignments
      ADD COLUMN assigned_hours DECIMAL(4,2) NULL AFTER assigned_on,
      ADD CONSTRAINT ck_assignment_hours CHECK (assigned_hours IS NULL OR (assigned_hours > 0 AND assigned_hours <= 8));
  END IF;
END//
DELIMITER ;
CALL phase4_1_migrate();
DROP PROCEDURE phase4_1_migrate;

CREATE TABLE IF NOT EXISTS alerts (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  alert_type VARCHAR(40) NOT NULL,
  dedupe_key VARCHAR(190) NOT NULL,
  task_id BIGINT UNSIGNED NULL,
  employee_id BIGINT UNSIGNED NULL,
  message VARCHAR(500) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  read_on DATETIME NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_alert_dedupe (dedupe_key),
  KEY ix_alert_read (read_on, created_at),
  CONSTRAINT fk_alert_task FOREIGN KEY (task_id) REFERENCES tasks(id),
  CONSTRAINT fk_alert_employee FOREIGN KEY (employee_id) REFERENCES employees(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
