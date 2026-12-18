"""Application factory."""
import secrets

from flask import Flask, abort, render_template, request, session

from app import clock
from app.config import Config


def create_app(config_class=Config, scheduler=False):
    app = Flask(__name__)
    app.config.from_object(config_class)

    from app.routes.auth import auth_bp
    from app.routes.employees import employees_bp
    from app.routes.main import main_bp
    from app.routes.projects import projects_bp
    from app.routes.tasks import tasks_bp
    from app.routes.holidays import holidays_bp
    from app.routes.records import records_bp
    from app.routes.availability import availability_bp
    from app.routes.alerts import alerts_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(employees_bp)
    app.register_blueprint(projects_bp)
    app.register_blueprint(tasks_bp)
    app.register_blueprint(holidays_bp)
    app.register_blueprint(records_bp)
    app.register_blueprint(availability_bp)
    app.register_blueprint(alerts_bp)

    app.jinja_env.filters["dmy"] = lambda d: d.strftime("%d/%m/%Y") if d else "-"
    app.jinja_env.filters["dmy_time"] = lambda d: d.strftime("%d/%m/%Y %H:%M") if d else "-"

    @app.before_request
    def daily_checks():
        """Once per day per login session: tasks whose start date has arrived become In Progress."""
        if request.endpoint in (None, "static") or "admin_id" not in session:
            return
        from app.services import task_service
        today = clock.today().isoformat()
        if session.get("checked_on") != today:
            task_service.apply_auto_status()
            session["checked_on"] = today

    @app.before_request
    def check_csrf():
        """Every form submission must carry the token stored in the session."""
        if request.method == "POST":
            token = session.get("csrf_token")
            if not token or token != request.form.get("csrf_token"):
                abort(400)

    @app.context_processor
    def inject_csrf():
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_hex(16)
        return {"csrf_token": session["csrf_token"]}

    @app.errorhandler(400)
    def bad_request(_):
        return render_template("error.html", title="Request not accepted",
                               message="The form expired or was not valid. Go back, refresh the page and try again."), 400

    @app.errorhandler(404)
    def not_found(_):
        return render_template("error.html", title="Page not found",
                               message="The page you requested does not exist."), 404

    if scheduler:
        from app.services import scheduler as background
        background.start(app)
    return app
