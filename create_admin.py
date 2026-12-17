"""One-time command that creates the single Admin account. Run:  python create_admin.py"""
import getpass
import re
import sys

from werkzeug.security import generate_password_hash

from app import create_app
from app.repositories import admin_repo

app = create_app()
with app.app_context():
    if admin_repo.count() > 0:
        sys.exit("An Admin account already exists. Only one Admin is allowed.")
    email = input("Admin email: ").strip().lower()
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        sys.exit("Enter a valid email address.")
    password = getpass.getpass("Password (minimum 8 characters): ")
    if len(password) < 8:
        sys.exit("Password must be at least 8 characters.")
    if password != getpass.getpass("Confirm password: "):
        sys.exit("Passwords do not match.")
    admin_repo.create(email, generate_password_hash(password))
    print("Admin account created. You can now run:  python run.py")
