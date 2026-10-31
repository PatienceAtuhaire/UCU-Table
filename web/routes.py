"""web/routes.py : THE PAGES (one function per URL)

Each function below is a "route": it answers one URL. Notice how SHORT they
are. They only (1) read the request, (2) call the existing services, and
(3) hand the result to a template. No business rules live here.

URL map
    /login  /logout          sign in and out
    /order                   take an order (cashier or manager)
    /receipt/<id>            show a receipt
    /orders                  list all orders
    /kitchen                 live board of orders being prepared
    /orders/<id>/advance     POST buttons used by the board
    /orders/<id>/cancel
    /orders/<id>/rider
    /dashboard               sales dashboard      (manager only)
    /admin                   menu + privacy tools (manager only)

THE POST-REDIRECT-GET PATTERN: after a form is submitted successfully we
REDIRECT to a normal page instead of showing a page directly. Otherwise
pressing the browser's Refresh button would re-send the form and place the
same order twice.
"""
from datetime import datetime
from pathlib import Path

from flask import (Blueprint, current_app, flash, redirect, render_template,
                   request, send_file, session, url_for)

from app.exceptions import AppError
from app.models import Dessert, Drink, Meal, next_status
from app.reports import SalesReport
from app.services import OrderService

from .helpers import (build_payment, check_csrf, csrf_token, current_staff, get_db,
                      login_required, parse_lines, permission_required, safe_next,
                      whole_number)

bp = Blueprint("web", __name__)

# Columns of the kitchen board, left to right: (status, heading).
BOARD_COLUMNS = [("PAID", "New"), ("PREPARING", "Cooking"),
                 ("READY", "Ready"), ("OUT_FOR_DELIVERY", "Out for delivery")]
ITEM_KINDS = {"meal": Meal, "drink": Drink, "dessert": Dessert}


@bp.before_request
def protect_forms():
    """Runs before EVERY request: check the CSRF token on all form posts."""
    if request.method == "POST":
        check_csrf()


# ------------------------------------------------------------ login / logout
@bp.route("/")
@login_required
def home():
    return redirect(url_for("web.order_page"))


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        try:
            staff = get_db().login(request.form.get("username", ""),
                                   request.form.get("pin", ""))
        except AppError as err:
            flash(str(err), "error")
            return render_template("login.html"), 401
        session.clear()                       # start a fresh session (stops "session fixation")
        session["staff"] = {"staff_id": staff.staff_id, "username": staff.username,
                            "role": staff.role}
        return redirect(safe_next(request.args.get("next"), url_for("web.home")))
    return render_template("login.html")


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("web.login"))


# --------------------------------------------------------------- new order
@bp.route("/order", methods=["GET", "POST"])
@permission_required("place_order")
def order_page():
    db, staff = get_db(), current_staff()
    menu = db.list_menu()
    if request.method == "POST":
        form = request.form
        try:
            order = OrderService(db, staff).place_order(
                name=form.get("name", ""),
                phone=form.get("phone", ""),
                consent=form.get("consent") == "yes",      # a ticked checkbox sends "yes"
                lines=parse_lines(form, menu),
                payment=build_payment(form),
                order_type="DELIVERY" if form.get("order_type") == "DELIVERY" else "PICKUP",
                address=form.get("address", ""))
        except AppError as err:
            flash(str(err), "error")
            # Show the SAME form again with what the user typed (form=form),
            # so a small mistake does not mean starting over.
            return render_template("order.html", menu=menu, form=form), 422
        flash(f"Order #{order.order_id} placed. Total UGX {order.total:,}.", "success")
        return redirect(url_for("web.receipt_page", order_id=order.order_id))
    return render_template("order.html", menu=menu, form={})


@bp.route("/receipt/<int:order_id>")
@permission_required("view_receipt")
def receipt_page(order_id):
    data = get_db().load_receipt_data(order_id)      # NotFoundError becomes a 404 page
    return render_template("receipt.html", r=data, order_id=order_id)


@bp.route("/orders")
@permission_required("view_orders")
def orders_page():
    orders = list(reversed(get_db().list_orders()))   # newest first
    return render_template("orders.html", orders=orders)


# ------------------------------------------------------------- kitchen board
def action_label(order):
    """The text on the main button of a kitchen card."""
    if order["status"] == "READY":
        return "Hand over to customer" if order["order_type"] == "PICKUP" else "Send out for delivery"
    return {"PAID": "Start cooking", "PREPARING": "Mark ready",
            "OUT_FOR_DELIVERY": "Mark delivered"}[order["status"]]


def board_context():
    """Group the active orders into columns for the board template."""
    db = get_db()
    board = db.kitchen_board()
    for order in board:
        order["action"] = action_label(order)
        order["next_status"] = next_status(order["status"], order["order_type"])
    columns = [(status, title, [o for o in board if o["status"] == status])
               for status, title in BOARD_COLUMNS]
    return {"columns": columns, "riders": db.list_riders(), "total": len(board)}


@bp.route("/kitchen")
@permission_required("view_orders")
def kitchen_page():
    return render_template("kitchen.html", **board_context())


@bp.route("/kitchen/board")
@permission_required("view_orders")
def kitchen_board_fragment():
    """Just the board HTML. The page's JavaScript fetches this every few
    seconds and swaps it in, so staff see new orders without reloading."""
    return render_template("_board.html", **board_context())


def back_to(default_endpoint):
    return redirect(safe_next(request.form.get("next"), url_for(default_endpoint)))


@bp.route("/orders/<int:order_id>/advance", methods=["POST"])
@permission_required("advance_order")
def advance(order_id):
    try:
        new_status = OrderService(get_db(), current_staff()).advance_order(order_id)
        flash(f"Order #{order_id} is now {new_status.replace('_', ' ').lower()}.", "success")
    except AppError as err:
        flash(str(err), "error")
    return back_to("web.kitchen_page")


@bp.route("/orders/<int:order_id>/cancel", methods=["POST"])
@permission_required("cancel_order")
def cancel(order_id):
    try:
        OrderService(get_db(), current_staff()).cancel_order(order_id)
        flash(f"Order #{order_id} cancelled and stock returned.", "success")
    except AppError as err:
        flash(str(err), "error")
    return back_to("web.kitchen_page")


@bp.route("/orders/<int:order_id>/rider", methods=["POST"])
@permission_required("assign_rider")
def assign_rider(order_id):
    try:
        rider_id = whole_number(request.form.get("rider_id", ""), "Rider")
        OrderService(get_db(), current_staff()).assign_rider(order_id, rider_id)
        flash(f"Rider assigned to order #{order_id}.", "success")
    except AppError as err:
        flash(str(err), "error")
    return back_to("web.kitchen_page")


# ---------------------------------------------------------- manager dashboard
@bp.route("/dashboard")
@permission_required("view_reports")
def dashboard_page():
    report = SalesReport(get_db(), current_staff())
    by_day = report.revenue_by_day()
    by_method = report.revenue_by_payment_method()
    best = report.best_sellers(5)
    by_type = dict(report.orders_by_type())
    order_count = sum(by_type.values())
    revenue = report.total_revenue()

    def with_percent(pairs):
        """[(label, value)] -> [(label, value, percent_of_biggest)] for the bars."""
        biggest = max((v for _, v in pairs), default=1) or 1
        return [(label, value, round(value * 100 / biggest)) for label, value in pairs]

    return render_template(
        "dashboard.html", revenue=revenue, vat=report.vat_collected(),
        order_count=order_count, average=(revenue // order_count if order_count else 0),
        by_day=with_percent(by_day), by_method=with_percent(by_method),
        best=with_percent(best), by_type=by_type,
        forecast=report.forecast_revenue(), alerts=report.stock_alerts())


# ------------------------------------------------------------------- admin
@bp.route("/admin")
@permission_required("add_menu_item")
def admin_page():
    # One page gives a manager the menu, staff directory and private tools.
    return render_template("admin.html", menu=get_db().list_menu(),
                           staff_list=get_db().list_staff())


@bp.route("/admin/menu", methods=["POST"])
@permission_required("add_menu_item")
def admin_add_item():
    form = request.form
    try:
        kind = form.get("kind", "")
        if kind not in ITEM_KINDS:
            raise AppError("Choose meal, drink or dessert.")
        item = ITEM_KINDS[kind](None, form.get("name", ""),
                                whole_number(form.get("price", ""), "Price"),
                                whole_number(form.get("stock", ""), "Stock"))
        OrderService(get_db(), current_staff()).add_menu_item(item, kind)
        flash(f"Added {item.name} to the menu.", "success")
    except AppError as err:
        flash(str(err), "error")
    return redirect(url_for("web.admin_page"))


@bp.route("/admin/menu/<int:item_id>/price", methods=["POST"])
@permission_required("edit_menu_price")
def admin_update_price(item_id):
    """Let a manager change a current selling price in whole UGX."""
    try:
        price = whole_number(request.form.get("price", ""), "Price")
        item = OrderService(get_db(), current_staff()).update_menu_price(item_id, price)
        flash(f"Updated {item.name} to UGX {item.price:,}.", "success")
    except AppError as err:
        flash(str(err), "error")
    return redirect(url_for("web.admin_page"))


@bp.route("/admin/menu/<int:item_id>/stock", methods=["POST"])
@permission_required("adjust_menu_stock")
def admin_update_stock(item_id):
    """Correct a count; stock coverage on the dashboard is then recalculated."""
    try:
        stock = whole_number(request.form.get("stock", ""), "Stock")
        item = OrderService(get_db(), current_staff()).update_menu_stock(item_id, stock)
        flash(f"Updated {item.name} stock to {item.stock} units.", "success")
    except AppError as err:
        flash(str(err), "error")
    return redirect(url_for("web.admin_page"))


@bp.route("/admin/menu/<int:item_id>/delete", methods=["POST"])
@permission_required("delete_menu_item")
def admin_delete_item(item_id):
    """Remove a menu item only when it has never been used in an order."""
    try:
        item = OrderService(get_db(), current_staff()).delete_menu_item(item_id)
        flash(f"Removed {item.name} from the menu.", "success")
    except AppError as err:
        flash(str(err), "error")
    return redirect(url_for("web.admin_page"))


# --------------------------------------------------------- staff and backup
@bp.route("/admin/staff", methods=["POST"])
@permission_required("manage_staff")
def admin_add_staff():
    try:
        # Routes only read form values; OrderService applies permission and rules.
        staff = OrderService(get_db(), current_staff()).add_staff(
            request.form.get("username", ""), request.form.get("role", ""),
            request.form.get("pin", ""))
        flash(f"Added {staff.username} as {staff.role}.", "success")
    except AppError as err:
        flash(str(err), "error")
    return redirect(url_for("web.admin_page"))


@bp.route("/admin/staff/<int:staff_id>/pin", methods=["POST"])
@permission_required("manage_staff")
def admin_reset_staff_pin(staff_id):
    try:
        OrderService(get_db(), current_staff()).reset_staff_pin(
            staff_id, request.form.get("pin", ""))
        flash("Staff PIN updated.", "success")
    except AppError as err:
        flash(str(err), "error")
    return redirect(url_for("web.admin_page"))


@bp.route("/admin/staff/<int:staff_id>/delete", methods=["POST"])
@permission_required("manage_staff")
def admin_delete_staff(staff_id):
    try:
        username = OrderService(get_db(), current_staff()).delete_staff(staff_id)
        flash(f"Removed staff account: {username}.", "success")
    except AppError as err:
        flash(str(err), "error")
    return redirect(url_for("web.admin_page"))


@bp.route("/admin/backup", methods=["POST"])
@permission_required("run_backup")
def admin_backup():
    """Create and download a timestamped private database backup."""
    # A timestamp prevents a new download overwriting an earlier recovery copy.
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    # backups/ is intentionally excluded from Git because it can contain personal data.
    folder = Path(current_app.config["DB_PATH"]).parent / "backups"
    path = get_db().backup_to(folder / f"ucu-table-backup-{timestamp}.db")
    return send_file(path, as_attachment=True, download_name=path.name,
                     mimetype="application/x-sqlite3")


@bp.route("/admin/anonymise", methods=["POST"])
@permission_required("anonymise_customer")
def admin_anonymise():
    try:
        OrderService(get_db(), current_staff()).anonymise_customer(request.form.get("phone", ""))
        flash("Customer data erased. Their orders were kept for sales records.", "success")
    except AppError as err:
        flash(str(err), "error")
    return redirect(url_for("web.admin_page"))
