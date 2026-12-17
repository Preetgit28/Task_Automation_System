"""Settings come from the .env file, so no password is stored in the code."""
import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "development-only-key")
    DEBUG = os.getenv("FLASK_DEBUG", "0") == "1"
    TIMEZONE = "Asia/Kolkata"
    DB_TIME_ZONE = "+05:30"
    DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
    DB_PORT = int(os.getenv("DB_PORT", "3306"))
    DB_USER = os.getenv("DB_USER", "root")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")
    DB_NAME = os.getenv("DB_NAME", "Task_automation_system")
    DB_POOL_SIZE = 5
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
