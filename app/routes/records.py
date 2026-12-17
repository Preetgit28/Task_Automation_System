from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from app.services import employee_service, record_service as service
from app.utils import login_required

records_bp = Blueprint("records", __name__)


def _kind(kind):
    if kind not in service.KINDS:
        abort(404)
    return kind


def _form(kind, employee, values, errors, warnings, editing, record_id=None):
    return render_template("records/form.html", kind=kind, cfg=service.CONFIG[kind], employee=employee, values=values,
                           errors=errors, warnings=warnings, editing=editing, record_id=record_id)


@records_bp.route("/employees/<int:employee_id>/records")
@login_required
def employee_page(employee_id):
    employee = employee_service.get(employee_id)
    if employee is None:
        abort(404)
    return render_template("records/employee.html", employee=employee, data=service.employee_records(employee_id),
                           config=service.CONFIG, kinds=service.KINDS)


@records_bp.route("/employees/<int:employee_id>/records/<kind>/new", methods=["GET", "POST"])
@login_required
def new(employee_id, kind):
    _kind(kind)
    employee = employee_service.get(employee_id)
    if employee is None:
        abort(404)
    values, errors, warnings = {}, {}, []
    if request.method == "POST":
        new_id, values, errors, warnings = service.create(kind, employee_id, request.form, request.form.get("confirm_overlap") == "1")
        if new_id:
            flash(f"{service.CONFIG[kind]['title']} record added.", "success")
            return redirect(url_for("records.employee_page", employee_id=employee_id))
        values = request.form
    return _form(kind, employee, values, errors, warnings, False)


@records_bp.route("/records/<kind>/<int:record_id>/edit", methods=["GET", "POST"])
@login_required
def edit(kind, record_id):
    _kind(kind)
    record = service.get(kind, record_id)
    if record is None:
        abort(404)
    employee = employee_service.get(record["employee_id"])
    if record["status"] == "Cancelled":
        flash("A cancelled record cannot be edited.", "danger")
        return redirect(url_for("records.employee_page", employee_id=employee["id"]))
    values, errors, warnings = service.form_values(record), {}, []
    if request.method == "POST":
        saved, _, errors, warnings = service.update(kind, record, request.form, request.form.get("confirm_overlap") == "1")
        if saved:
            flash(f"{service.CONFIG[kind]['title']} record updated.", "success")
            return redirect(url_for("records.employee_page", employee_id=employee["id"]))
        values = request.form
    return _form(kind, employee, values, errors, warnings, True, record_id)


@records_bp.route("/records/<kind>/<int:record_id>/cancel", methods=["POST"])
@login_required
def cancel(kind, record_id):
    _kind(kind)
    record = service.get(kind, record_id)
    if record is None:
        abort(404)
    service.cancel(kind, record_id)
    flash("Record cancelled. It stays in the history and no longer affects availability.", "success")
    return redirect(url_for("records.employee_page", employee_id=record["employee_id"]))
