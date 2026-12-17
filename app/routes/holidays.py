from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from app import clock
from app.services import holiday_service as service
from app.utils import login_required

holidays_bp = Blueprint("holidays", __name__, url_prefix="/holidays")


@holidays_bp.route("/", methods=["GET", "POST"])
@login_required
def list_view():
    values, errors = {}, {}
    if request.method == "POST":
        values, errors = service.create(request.form)
        if not errors:
            flash("Holiday added.", "success")
            return redirect(url_for("holidays.list_view"))
    return render_template("holidays/list.html", holidays=service.list_all(), values=values, errors=errors, today=clock.today())


@holidays_bp.route("/<int:holiday_id>/edit", methods=["GET", "POST"])
@login_required
def edit(holiday_id):
    holiday = service.get(holiday_id)
    if holiday is None:
        abort(404)
    values, errors = holiday, {}
    if request.method == "POST":
        values, errors = service.update(holiday_id, request.form)
        if not errors:
            flash("Holiday updated.", "success")
            return redirect(url_for("holidays.list_view"))
    return render_template("holidays/edit.html", values=values, errors=errors, holiday=holiday)


@holidays_bp.route("/<int:holiday_id>/delete", methods=["POST"])
@login_required
def delete(holiday_id):
    if service.get(holiday_id) is None:
        abort(404)
    service.delete(holiday_id)
    flash("Holiday removed.", "success")
    return redirect(url_for("holidays.list_view"))
