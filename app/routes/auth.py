from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from app.services import auth_service

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if "admin_id" in session:
        return redirect(url_for("main.home"))
    if request.method == "POST":
        admin = auth_service.authenticate(request.form.get("email"), request.form.get("password"))
        if admin:
            session.clear()  # fresh session at login
            session["admin_id"] = admin["id"]
            session["admin_email"] = admin["email"]
            return redirect(url_for("main.home"))
        flash("Invalid email or password.", "danger")
    return render_template("login.html")


@auth_bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("auth.login"))
