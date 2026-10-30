"""web/helpers.py : THE SMALL TOOLS THE ROUTES SHARE

Database access per request, login checks, CSRF protection, and turning the
text that arrives from an HTML form into the Python objects our services
expect. Keeping these here keeps routes.py short and readable.
"""
import hmac
import secrets
from functools import wraps

from flask import abort, current_app, g, redirect, request, session, url_for

from app.database import Database
from app.exceptions import InvalidDataError
from app.payments import CashPayment, MobileMoneyPayment
from app.security import Staff


# ---------------------------------------------------------------- database
def get_db():
    """One database connection per web request.

    Why per request? Flask can handle several requests at once in different
    threads, and a SQLite connection must stay in the thread that made it.
    `g` is Flask's scratch space that lives for exactly one request.
    """
    if "db" not in g:
        g.db = Database(current_app.config["DB_PATH"])
    return g.db


def close_db(exception=None):
    """Called automatically when the request ends (see create_app)."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


# ------------------------------------------------------------------- login
def current_staff():
    """The logged-in Staff object, or None.

    After login we keep three small facts in the session cookie. The cookie is
    SIGNED with SECRET_KEY: the browser can read it but cannot change it
    without us noticing.
    """
    if "staff_cache" in g:
        return g.staff_cache
    data = session.get("staff")
    g.staff_cache = Staff(data["username"], data["role"], data["staff_id"]) if data else None
    return g.staff_cache


def safe_next(target, default):
    """Only follow a "?next=/some/page" if it stays on OUR site.

    Without this check an attacker could craft a login link that sends you to
    their website afterwards ("open redirect")."""
    if target and target.startswith("/") and not target.startswith("//") and "\\" not in target:
        return target
    return default


def login_required(view):
    """Decorator: send visitors who are not logged in to the login page."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        if current_staff() is None:
            return redirect(url_for("web.login", next=request.path))
        return view(*args, **kwargs)
    return wrapper


def permission_required(action):
    """Decorator: login AND the permission for `action` (see app/security.py).

    staff.require() raises PermissionDeniedError, which create_app turns into
    the friendly "Not allowed" page. The same rule table protects the console
    app and the web app."""
    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            staff = current_staff()
            if staff is None:
                return redirect(url_for("web.login", next=request.path))
            staff.require(action)
            return view(*args, **kwargs)
        return wrapper
    return decorator


# -------------------------------------------------------------------- CSRF
def csrf_token():
    """A random secret stored in the session and placed in every form.

    CSRF ("cross-site request forgery"): a bad website could make YOUR browser
    secretly POST to our site using YOUR login. Because only our own pages
    know the token, forged posts are rejected."""
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return session["csrf"]


def check_csrf():
    """Reject any POST whose form token does not match the session's."""
    sent = request.form.get("csrf_token", "")
    if not sent or not hmac.compare_digest(sent, session.get("csrf", "")):
        abort(400)


# --------------------------------------------------------- reading the form
def whole_number(text, label):
    """'3,000' or ' 12 ' -> 3000 / 12. Anything else is a friendly error."""
    try:
        return int(str(text).replace(",", "").strip())
    except ValueError:
        raise InvalidDataError(f"{label} must be a whole number.") from None


def parse_lines(form, menu):
    """Read the quantity boxes (qty_1, qty_2 ...) into [(item_id, quantity)]."""
    lines = []
    for item in menu:
        quantity = whole_number(form.get(f"qty_{item.item_id}") or "0", f"Quantity of {item.name}")
        if quantity < 0:
            raise InvalidDataError("Quantities cannot be negative.")
        if quantity > 0:
            lines.append((item.item_id, quantity))
    return lines


def build_payment(form):
    """Turn the chosen payment option into the right Payment object.

    This is the ONLY place the web layer knows about payment types; after this
    the service just calls payment.pay() (polymorphism)."""
    method = form.get("payment", "cash")
    if method == "cash":
        return CashPayment(whole_number(form.get("cash_given", ""), "Cash given"))
    if method in ("mtn", "airtel"):
        return MobileMoneyPayment(method, form.get("momo_phone", ""),
                                  whole_number(form.get("momo_balance", ""), "Wallet balance"))
    raise InvalidDataError("Choose a payment method.")
