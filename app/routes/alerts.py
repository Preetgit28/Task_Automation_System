from flask import Blueprint, jsonify, redirect, render_template, request, url_for

from app.services import alert_service
from app.utils import login_required

alerts_bp = Blueprint("alerts", __name__, url_prefix="/alerts")


@alerts_bp.route("/")
@login_required
def index():
    return render_template("alerts/index.html", alerts=alert_service.unread())


@alerts_bp.route("/unread")
@login_required
def unread():
    return jsonify(alerts=alert_service.unread())


@alerts_bp.route("/<int:alert_id>/read", methods=["POST"])
@login_required
def mark_read(alert_id):
    alert_service.mark_read(alert_id)
    return redirect(url_for("alerts.index"))
