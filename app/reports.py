"""reports.py : SALES ANALYTICS FOR THE MANAGER

Each method answers one business question using an SQL summary query
(SUM, COUNT, GROUP BY). Cancelled orders are excluded: they earned nothing.

Only a manager may read reports, so every method starts with require().

DATA-DRIVEN DECISIONS (the "intelligent analytics" part of the course brief):
  * forecast_revenue()  predicts tomorrow's sales with a MOVING AVERAGE.
  * stock_alerts()      estimates how many days each item will last and flags
                        items to re-order. Both turn past data into an action.
"""
from . import config


def moving_average(values, window):
    """Average of the last `window` numbers (a plain function: easy to test).

    Example: moving_average([10, 20, 30, 40], 2) -> 35.0  (the mean of 30 and 40)
    A moving average smooths day-to-day noise; it is the simplest honest
    forecast: "tomorrow will look like the recent past".
    """
    recent = list(values)[-window:]
    if not recent:
        return 0.0
    return sum(recent) / len(recent)


class SalesReport:
    """Manager-only summaries of sales, each written as an SQL query."""

    def __init__(self, db, staff):
        """Needs the database to query and the staff member who is asking."""
        self.db = db
        self.staff = staff

    def _rows(self, sql, params=()):
        """Check the manager permission, then run a query and return its rows."""
        self.staff.require("view_reports")
        return self.db.conn.execute(sql, params).fetchall()

    def total_revenue(self):
        """Money taken from every order that was not cancelled."""
        row = self._rows("SELECT COALESCE(SUM(total),0) AS t FROM orders "
                         "WHERE status != 'CANCELLED'")[0]
        return row["t"]

    def vat_collected(self):
        """The VAT contained in that revenue."""
        row = self._rows("SELECT COALESCE(SUM(vat_amount),0) AS t FROM orders "
                         "WHERE status != 'CANCELLED'")[0]
        return row["t"]

    def best_sellers(self, top_n=3):
        """The top_n items by units sold, as (name, units) pairs."""
        rows = self._rows(
            "SELECT m.name, SUM(oi.quantity) AS units FROM order_items oi "
            "JOIN menu_items m USING(item_id) JOIN orders o USING(order_id) "
            "WHERE o.status != 'CANCELLED' GROUP BY m.name "
            "ORDER BY units DESC LIMIT ?", (top_n,))
        return [(r["name"], r["units"]) for r in rows]

    def revenue_by_day(self):
        """Revenue for each calendar day, as (date, amount) pairs."""
        rows = self._rows(
            "SELECT substr(created_at,1,10) AS day, SUM(total) AS t FROM orders "
            "WHERE status != 'CANCELLED' GROUP BY day ORDER BY day")
        return [(r["day"], r["t"]) for r in rows]

    def revenue_by_payment_method(self):
        """Revenue split by cash, MTN MoMo and Airtel Money."""
        rows = self._rows(
            "SELECT p.method, SUM(o.total) AS t FROM orders o "
            "JOIN payments p USING(order_id) WHERE o.status != 'CANCELLED' "
            "GROUP BY p.method ORDER BY t DESC")
        return [(r["method"], r["t"]) for r in rows]

    def orders_by_type(self):
        """How many orders were pickup and how many were delivery."""
        rows = self._rows("SELECT order_type, COUNT(*) AS n FROM orders "
                          "WHERE status != 'CANCELLED' GROUP BY order_type")
        return [(r["order_type"], r["n"]) for r in rows]

    def forecast_revenue(self, days_ahead=1):
        """Predict revenue for the next `days_ahead` days (whole UGX).

        Method: average the daily revenue of the last FORECAST_WINDOW_DAYS days
        that had sales, then multiply by days_ahead. It is a baseline, not a
        crystal ball: with few days of data it is rough, and it ignores
        weekends and holidays (a good report topic: how to improve it).
        """
        daily = [amount for _, amount in self.revenue_by_day()]
        return round(moving_average(daily, config.FORECAST_WINDOW_DAYS) * days_ahead)

    def stock_alerts(self):
        """Which items to re-order, most urgent first.

        For each menu item we compute:
          units_per_day = units sold / number of days with sales
          days_left     = stock / units_per_day   (None when nothing has sold)
        An item is "LOW" when its stock is at or below LOW_STOCK_LEVEL, or
        when it will run out in under 2 days at the current rate.
        Returns a list of dicts: name, stock, units_per_day, days_left, level.
        """
        self.staff.require("view_reports")
        days = max(1, len(self.revenue_by_day()))
        sold = {r["item_id"]: r["units"] for r in self.db.conn.execute(
            "SELECT oi.item_id, SUM(oi.quantity) AS units FROM order_items oi "
            "JOIN orders o USING(order_id) WHERE o.status != 'CANCELLED' "
            "GROUP BY oi.item_id")}
        alerts = []
        for item in self.db.list_menu():
            per_day = sold.get(item.item_id, 0) / days
            # This is stock coverage, not an expiry date: stock divided by sales rate.
            days_left = round(item.stock / per_day, 1) if per_day else None
            low = item.stock <= config.LOW_STOCK_LEVEL or (days_left is not None and days_left < 2)
            alerts.append({"name": item.name, "stock": item.stock,
                           "units_per_day": round(per_day, 1), "days_left": days_left,
                           "level": "LOW" if low else "OK"})
        # LOW first, then by the shortest estimated stock coverage.
        alerts.sort(key=lambda a: (a["level"] != "LOW",
                                   a["days_left"] if a["days_left"] is not None else 1e9))
        return alerts

    def as_text(self):
        """Combine every report into one printable block of text."""
        lines = [f"Total revenue : UGX {self.total_revenue():,}",
                 f"VAT included  : UGX {self.vat_collected():,}", "", "Best sellers:"]
        lines += [f"  {n:<18}{u:>5} units" for n, u in self.best_sellers()]
        lines += ["", "Revenue by day:"]
        lines += [f"  {d}  UGX {t:>10,}" for d, t in self.revenue_by_day()]
        lines += ["", "Revenue by payment method:"]
        lines += [f"  {m:<14} UGX {t:>10,}" for m, t in self.revenue_by_payment_method()]
        lines += ["", "Orders by type:"]
        lines += [f"  {k:<10}{n:>4}" for k, n in self.orders_by_type()]
        lines += ["", f"Forecast for tomorrow: UGX {self.forecast_revenue():,}  (moving average)",
                  "", "Stock alerts (LOW = re-order):"]
        for a in self.stock_alerts():
            left = ("no sales yet" if a["days_left"] is None
                    else f"estimated stock days: {a['days_left']}")
            lines.append(f"  {a['level']:<4} {a['name']:<18}{a['stock']:>4} in stock, {left}")
        return "\n".join(lines)
