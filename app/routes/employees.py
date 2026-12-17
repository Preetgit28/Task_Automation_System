from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from app.services import assignment_service
from app.services import employee_service as service
from app.utils import login_required

employees_bp = Blueprint("employees", __name__, url_prefix="/employees")


@employees_bp.route("/")
@login_required
def list_view():
    status = request.args.get("status", "active")
    query = request.args.get("q", "")
    return render_template("employees/list.html", employees=service.list_employees(status, query),
                           status=status, q=query)


@employees_bp.route("/new", methods=["GET", "POST"])
@login_required
def new():
    values, errors = {}, {}
    if request.method == "POST":
        new_id, values, errors = service.create(request.form)
        if new_id:
            flash("Employee added.", "success")
            return redirect(url_for("employees.list_view"))
    return render_template("employees/form.html", title="Add Employee", values=values, errors=errors, editing=False)


@employees_bp.route("/<int:employee_id>/edit", methods=["GET", "POST"])
@login_required
def edit(employee_id):
    employee = service.get(employee_id)
    if employee is None:
        abort(404)
    values, errors = employee, {}
    if request.method == "POST":
        values, errors = service.update(employee_id, request.form)
        if not errors:
            flash("Employee updated.", "success")
            return redirect(url_for("employees.list_view"))
    return render_template("employees/form.html", title="Edit Employee", values=values, errors=errors, editing=True)


@employees_bp.route("/<int:employee_id>/status", methods=["POST"])
@login_required
def change_status(employee_id):
    if service.get(employee_id) is None:
        abort(404)
    activate = request.form.get("action") == "activate"
    if not activate and assignment_service.unfinished_for(employee_id):
        flash("This employee has unfinished tasks. Choose replacements, then deactivate.", "warning")
        return redirect(url_for("employees.handover", employee_id=employee_id))
    service.set_active(employee_id, activate)
    flash("Employee activated." if activate else "Employee deactivated.", "success")
    return redirect(url_for("employees.list_view", status=request.form.get("return_status", "active")))


@employees_bp.route("/<int:employee_id>/handover", methods=["GET", "POST"])
@login_required
def handover(employee_id):
    employee = service.get(employee_id)
    if employee is None:
        abort(404)
    if not employee["is_active"]:
        return redirect(url_for("employees.list_view"))
    if request.method == "POST":
        error = assignment_service.deactivate_with_handover(employee_id, request.form)
        if not error:
            flash("Employee deactivated.", "success")
            return redirect(url_for("employees.list_view"))
        flash(error, "danger")
    return render_template("employees/handover.html", employee=employee,
                           tasks=assignment_service.handover_options(employee_id))
