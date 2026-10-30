"""web/__init__.py : BUILDING THE WEB APPLICATION  (the "application factory")

WHAT IS THIS FOLDER?
The console app (main.py) and this web app are TWO DIFFERENT SCREENS on top of
the SAME business logic in app/. Nothing in app/ was changed to add the web
interface except two small database helpers. That is the payoff of keeping
screens separate from rules:

      browser  ->  web/routes.py  ->  app/services.py  ->  app/database.py
      (screen)     (this folder)      (rules, unchanged)    (SQL, unchanged)

HOW A WEB REQUEST WORKS (read this once, it explains everything):
  1. The browser asks for a URL, e.g. GET /kitchen.
  2. Flask finds the matching function in routes.py (a "route" or "view").
  3. That function asks OrderService / SalesReport (our existing code) for data.
  4. It passes the data to a template (web/templates/*.html), which Jinja turns
     into HTML.
  5. The browser shows the HTML, styled by web/static/css/style.css.

create_app() is called a "factory" because it builds a fresh, configured app
each time. Tests use that to get an app that points at a temporary database.
"""
import os
import secrets
from pathlib import Path

from flask import Flask, render_template

from app import config
from app.database import Database
from app.exceptions import AppError, NotFoundError, PermissionDeniedError
from app.seed import seed_if_empty

from .helpers import close_db, csrf_token, current_staff
from .routes import bp

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def create_app(db_path=None):
    """Create and configure the Flask application."""
    flask_app = Flask(__name__)            # finds web/templates and web/static automatically

    # Where the data lives: the same food.db the console app uses by default.
    flask_app.config["DB_PATH"] = str(db_path or PROJECT_ROOT / "food.db")

    # SECRET_KEY signs the login cookie so nobody can forge "I am the manager".
    # Set FOOD_SECRET_KEY to keep logins valid across restarts. If it is not
    # set we invent a random key, so everyone is simply logged out on restart.
    flask_app.config["SECRET_KEY"] = os.environ.get("FOOD_SECRET_KEY") or secrets.token_hex(32)
    flask_app.config["SESSION_COOKIE_HTTPONLY"] = True      # JavaScript cannot read the cookie
    flask_app.config["SESSION_COOKIE_SAMESITE"] = "Lax"     # not sent on cross-site POSTs
    # Secure cookies are essential behind HTTPS. Local demo URLs use HTTP, so
    # this turns on only when the demonstrator explicitly starts in HTTPS mode.
    flask_app.config["SESSION_COOKIE_SECURE"] = os.environ.get("FOOD_HTTPS") == "1"

    # First run: make sure the tables, demo staff, menu and riders exist.
    db = Database(flask_app.config["DB_PATH"])
    seed_if_empty(db)
    db.close()

    # Close the per-request database connection when each request ends.
    flask_app.teardown_appcontext(close_db)
    flask_app.register_blueprint(bp)

    register_template_helpers(flask_app)
    register_error_pages(flask_app)
    register_security_headers(flask_app)
    return flask_app


def register_template_helpers(flask_app):
    """Small things every template can use."""

    @flask_app.template_filter("ugx")
    def ugx(amount):
        """{{ 12000|ugx }} -> 12,000"""
        return f"{int(amount):,}"

    @flask_app.template_filter("when")
    def when(iso_text):
        """{{ '2026-10-27T12:30:00'|when }} -> 27 Oct 12:30"""
        from datetime import datetime
        return datetime.fromisoformat(iso_text).strftime("%d %b %H:%M")

    @flask_app.context_processor
    def inject_globals():
        """Variables available in EVERY template without passing them."""
        staff = current_staff()
        return {
            "staff": staff,
            "can": (lambda action: bool(staff and staff.can(action))),
            "csrf_token": csrf_token,
            "biz": config,           # so templates can show biz.DELIVERY_FEE etc.
        }


def register_error_pages(flask_app):
    """Friendly pages instead of ugly default errors."""

    def show(code, title, message):
        return render_template("error.html", code=code, title=title, message=message), code

    @flask_app.errorhandler(PermissionDeniedError)
    def forbidden(err):
        return show(403, "Not allowed", str(err))

    @flask_app.errorhandler(NotFoundError)
    def missing(err):
        return show(404, "Not found", str(err))

    @flask_app.errorhandler(AppError)
    def app_error(err):
        return show(400, "Something went wrong", str(err))

    @flask_app.errorhandler(404)
    def page_missing(err):
        return show(404, "Page not found", "That page does not exist.")

    @flask_app.errorhandler(400)
    def bad_request(err):
        return show(400, "Bad request", "The form was not valid or has expired. Go back and try again.")

    @flask_app.errorhandler(500)
    def server_error(err):
        return show(500, "Server error", "Something unexpected happened. Nothing was saved.")


def register_security_headers(flask_app):
    """Extra instructions we send to the browser with every page."""

    @flask_app.after_request
    def add_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"       # do not guess file types
        response.headers["X-Frame-Options"] = "DENY"                 # nobody may embed us in a frame
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Cache-Control"] = "no-store" if response.content_type.startswith("text/html") else response.headers.get("Cache-Control", "")
        # Content-Security-Policy: only load scripts/styles/images from OUR OWN
        # server. This stops injected scripts from other sites. (Inline styles
        # are allowed because the dashboard bars use style="--pct: 70%".)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; "
            "form-action 'self'; frame-ancestors 'none'")
        return response
