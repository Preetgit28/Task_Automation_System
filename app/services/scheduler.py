"""Background scheduler for task starts and alert generation."""
import threading

from flask import current_app

from app.services import alert_service, task_service


def run_cycle():
    task_service.apply_auto_status()
    alert_service.generate()


def _loop(app, interval):
    with app.app_context():
        while True:
            try:
                run_cycle()
            except Exception as exc:
                app.logger.exception("Scheduled cycle failed: %s", exc)
            threading.Event().wait(interval)


def start(app, interval=300):
    thread = threading.Thread(target=_loop, args=(app, interval), daemon=True,
                              name="task-automation-scheduler")
    thread.start()
    return thread
