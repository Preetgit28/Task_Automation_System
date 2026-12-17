from flask import Blueprint, abort, render_template, request

from app import clock
from app.services import availability_service as service, employee_service
from app.utils import login_required

availability_bp = Blueprint("availability", __name__, url_prefix="/availability")


def _range():
    return service.parse_range(request.args.get("start"), request.args.get("end"), clock.today())


@availability_bp.route("/")
@login_required
def index():
    start, end, error = _range()
    results = service.compute(start, end) if not error else []
    return render_template("availability/index.html", start=start, end=end, error=error, results=results)


@availability_bp.route("/employee/<int:employee_id>")
@login_required
def detail(employee_id):
    employee = employee_service.get(employee_id)
    if employee is None:
        abort(404)
    start, end, error = _range()
    result = None
    if not error:
        result = next((r for r in service.compute(start, end) if r["employee"]["id"] == employee_id), None)
    return render_template("availability/detail.html", employee=employee, start=start, end=end, error=error, result=result)
