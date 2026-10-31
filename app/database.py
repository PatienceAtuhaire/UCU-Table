"""database.py : SAVING AND LOADING  (the only file that contains SQL)

Why keep SQL in one place? The models know nothing about SQL and this class
knows nothing about business rules. Either side can change without breaking
the other. This idea is called SEPARATION OF CONCERNS.

The table design lives in database/schema.sql; this file runs it.
"""
# Standard library: ships with Python, nothing to install.
import sqlite3                      # the built-in database engine
from datetime import datetime         # timestamps
from pathlib import Path              # file paths that work on any computer

# Our own files. A leading dot means "this same folder (app)", so
# "from .models import X" reads "from app/models.py take X".
from .exceptions import AppError, InvalidDataError, NotFoundError, PermissionDeniedError
from .models import ITEM_TYPES, Customer
from .receipt import make_receipt_number, simulated_fiscal_ref
from .security import Staff, hash_pin, verify_pin
from .validators import check_text, normalise_ug_phone

SCHEMA_FILE = Path(__file__).resolve().parent.parent / "database" / "schema.sql"


def now_text():
    """Current time as text, the way we store dates (ISO format)."""
    return datetime.now().isoformat(timespec="seconds")


class Database:
    """All reading and writing of the SQLite file happens through this class."""

    def __init__(self, path="food.db"):
        """Open (or create) the database file and build the tables from schema.sql."""
        # Tests use ":memory:"; normal use passes the path to food.db.
        try:
            self.conn = sqlite3.connect(path)
            self.conn.row_factory = sqlite3.Row            # access columns by name
            self.conn.execute("PRAGMA foreign_keys = ON")  # enforce links between tables
            self.conn.executescript(SCHEMA_FILE.read_text(encoding="utf-8"))
        except (sqlite3.Error, OSError) as exc:
            raise AppError(f"Could not open the database: {exc}") from exc

    # ---------------------------------------------------------------- staff
    def add_staff(self, username, role, pin):
        """Create a staff account. Only a salted hash of the PIN is stored."""
        # Never accept arbitrary role text: permissions are defined in security.py.
        if role not in ("cashier", "manager"):
            raise InvalidDataError("Role must be cashier or manager.")
        pin_hash, salt = hash_pin(pin)                      # never store the PIN itself
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO staff(username, role, pin_hash, salt) VALUES (?,?,?,?)",
                (check_text(username, "Username"), role, pin_hash, salt))
        return Staff(username, role, cur.lastrowid)

    def has_staff(self):
        """True if at least one staff account exists (used by the first-run seed)."""
        return self.conn.execute("SELECT COUNT(*) FROM staff").fetchone()[0] > 0

    def login(self, username, pin):
        """Check username and PIN; return a Staff object or raise PermissionDeniedError."""
        row = self.conn.execute("SELECT * FROM staff WHERE username=?",
                                (username.strip(),)).fetchone()
        # One generic message for both "no such user" and "wrong PIN", so an
        # attacker cannot discover which usernames exist.
        if row is None or not verify_pin(pin, row["pin_hash"], row["salt"]):
            raise PermissionDeniedError("Wrong username or PIN.")
        return Staff(row["username"], row["role"], row["staff_id"])

    def list_staff(self):
        """Return staff accounts without exposing any PIN hashes."""
        # A manager needs names and roles, not sensitive authentication fields.
        return self.conn.execute(
            "SELECT staff_id, username, role FROM staff ORDER BY role DESC, username").fetchall()

    def reset_staff_pin(self, staff_id, pin):
        """Replace a forgotten PIN with a freshly salted hash."""
        # hash_pin validates the PIN and creates a new random salt each time.
        pin_hash, salt = hash_pin(pin)
        with self.conn:
            result = self.conn.execute(
                "UPDATE staff SET pin_hash=?, salt=? WHERE staff_id=?",
                (pin_hash, salt, staff_id))
        if result.rowcount == 0:
            raise NotFoundError("That staff account no longer exists.")

    def delete_staff(self, staff_id):
        """Delete an unused account, while keeping operational records valid."""
        row = self.conn.execute("SELECT * FROM staff WHERE staff_id=?", (staff_id,)).fetchone()
        if row is None:
            raise NotFoundError("That staff account no longer exists.")
        if row["role"] == "manager":
            # Removing the final manager would lock everyone out of administration.
            managers = self.conn.execute(
                "SELECT COUNT(*) FROM staff WHERE role='manager'").fetchone()[0]
            if managers <= 1:
                raise InvalidDataError("Keep at least one manager account.")
        used = self.conn.execute("SELECT 1 FROM orders WHERE staff_id=? LIMIT 1",
                                 (staff_id,)).fetchone()
        if used:
            # Keep the account when an order references it; receipts remain traceable.
            raise InvalidDataError("This staff member has orders on record and cannot be deleted.")
        with self.conn:
            self.conn.execute("DELETE FROM staff WHERE staff_id=?", (staff_id,))
        return row["username"]

    def backup_to(self, destination):
        """Make a consistent SQLite copy without exposing the live connection."""
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(destination) as backup:
            # SQLite's backup API copies a consistent snapshot while the app is open.
            self.conn.backup(backup)
        return destination

    # ----------------------------------------------------------------- menu
    def add_menu_item(self, item, kind):
        """Insert a new menu item and give it the id the database generated."""
        # ``?`` placeholders keep user text separate from the SQL command.
        with self.conn:                       # commit on success, undo on error
            cur = self.conn.execute(
                "INSERT INTO menu_items(kind, name, price, stock) VALUES (?,?,?,?)",
                (kind, item.name, item.price, item.stock))
        item.item_id = cur.lastrowid
        return item

    @staticmethod
    def _row_to_item(row):
        """Turn one database row into a Meal, Drink or Dessert object."""
        cls = ITEM_TYPES[row["kind"]]         # "meal" -> Meal, "drink" -> Drink ...
        return cls(row["item_id"], row["name"], row["price"], row["stock"])

    def get_menu_item(self, item_id):
        """Load one menu item by id, or return None if it does not exist."""
        row = self.conn.execute("SELECT * FROM menu_items WHERE item_id=?",
                                (item_id,)).fetchone()
        return self._row_to_item(row) if row else None

    def list_menu(self):
        """Load the whole menu as a list of item objects."""
        rows = self.conn.execute("SELECT * FROM menu_items ORDER BY item_id")
        return [self._row_to_item(r) for r in rows]

    def update_menu_price(self, item_id, price):
        """Save a manager-approved price change for one existing menu item."""
        with self.conn:
            result = self.conn.execute("UPDATE menu_items SET price=? WHERE item_id=?",
                                       (price, item_id))
        if result.rowcount == 0:
            raise NotFoundError("That menu item no longer exists.")

    def update_menu_stock(self, item_id, stock):
        """Save a manager-verified physical stock count."""
        with self.conn:
            result = self.conn.execute("UPDATE menu_items SET stock=? WHERE item_id=?",
                                       (stock, item_id))
        if result.rowcount == 0:
            raise NotFoundError("That menu item no longer exists.")

    def delete_menu_item(self, item_id):
        """Delete an unused item; ordered items stay for receipt accuracy."""
        item = self.get_menu_item(item_id)
        if item is None:
            raise NotFoundError("That menu item no longer exists.")
        used = self.conn.execute("SELECT 1 FROM order_items WHERE item_id=? LIMIT 1",
                                 (item_id,)).fetchone()
        if used:
            raise InvalidDataError(
                "This item has order history, so it cannot be deleted. Change its price instead.")
        with self.conn:
            self.conn.execute("DELETE FROM menu_items WHERE item_id=?", (item_id,))
        return item

    # ------------------------------------------------------------ customers
    def find_or_create_customer(self, customer):
        """Reuse the customer with this phone number, or store a new one."""
        row = self.conn.execute("SELECT * FROM customers WHERE phone=?",
                                (customer.phone,)).fetchone()
        if row:
            return Customer(row["name"], row["phone"], True, row["customer_id"])
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO customers(name, phone, consent, created_at) VALUES (?,?,1,?)",
                (customer.name, customer.phone, now_text()))
        customer.customer_id = cur.lastrowid
        return customer

    def anonymise_customer(self, phone):
        """RIGHT TO BE FORGOTTEN: overwrite name and phone but keep the orders
        (they are still needed for sales and tax records)."""
        phone = normalise_ug_phone(phone)
        row = self.conn.execute("SELECT customer_id FROM customers WHERE phone=?",
                                (phone,)).fetchone()
        if row is None:
            raise NotFoundError("No customer with that phone number.")
        with self.conn:
            self.conn.execute(
                "UPDATE customers SET name='ANONYMISED', phone=?, consent=0, anonymised_at=? "
                "WHERE customer_id=?",
                (f"ANON-{row['customer_id']}", now_text(), row["customer_id"]))

    # --------------------------------------------------------------- riders
    def add_rider(self, name, phone):
        """Register a delivery rider and return the new rider id."""
        with self.conn:
            cur = self.conn.execute("INSERT INTO riders(name, phone) VALUES (?,?)",
                                    (check_text(name, "Rider name"), normalise_ug_phone(phone)))
        return cur.lastrowid

    def list_riders(self):
        """Return all active riders."""
        return self.conn.execute(
            "SELECT * FROM riders WHERE active=1 ORDER BY rider_id").fetchall()

    def assign_rider(self, order_id, rider_id):
        """Attach a rider to a delivery order (refused for pickup orders)."""
        rider = self.conn.execute("SELECT 1 FROM riders WHERE rider_id=? AND active=1",
                                  (rider_id,)).fetchone()
        if rider is None:
            raise NotFoundError(f"No active rider with id {rider_id}.")
        with self.conn:
            cur = self.conn.execute("UPDATE deliveries SET rider_id=? WHERE order_id=?",
                                    (rider_id, order_id))
        if cur.rowcount == 0:
            raise InvalidDataError("That order is not a delivery order.")

    # --------------------------------------------------------------- orders
    def save_order(self, order, staff, payment_method, amount, reference):
        """Save the order, its lines, payment, delivery details, receipt and
        new stock levels in ONE transaction: everything is stored, or (if
        anything fails) nothing is."""
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO orders(customer_id, staff_id, order_type, status, created_at,"
                " delivery_fee, total, vat_amount) VALUES (?,?,?,?,?,?,?,?)",
                (order.customer.customer_id, staff.staff_id, order.order_type,
                 order.status, order.created_at.isoformat(timespec="seconds"),
                 order.delivery_fee, order.total, order.vat_amount))
            order.order_id = cur.lastrowid
            for line in order.items:
                self.conn.execute("INSERT INTO order_items VALUES (?,?,?,?)",
                                  (order.order_id, line.item.item_id,
                                   line.quantity, line.unit_price))
                self.conn.execute("UPDATE menu_items SET stock=? WHERE item_id=?",
                                  (line.item.stock, line.item.item_id))
            self.conn.execute(
                "INSERT INTO payments(order_id, method, amount, reference, paid_at)"
                " VALUES (?,?,?,?,?)",
                (order.order_id, payment_method, amount, reference, now_text()))
            if order.order_type == "DELIVERY":
                self.conn.execute("INSERT INTO deliveries(order_id, address) VALUES (?,?)",
                                  (order.order_id, order.delivery_address))
            order.receipt_no = make_receipt_number(order.created_at, order.order_id)
            self.conn.execute(
                "INSERT INTO receipts(order_id, receipt_no, vat_amount, fiscal_ref, issued_at)"
                " VALUES (?,?,?,?,?)",
                (order.order_id, order.receipt_no, order.vat_amount,
                 simulated_fiscal_ref(order.receipt_no), now_text()))
        return order

    def get_order_row(self, order_id):
        """Fetch one order (plus delivery details) as a row, or raise NotFoundError."""
        row = self.conn.execute(
            "SELECT o.*, d.address, d.rider_id FROM orders o "
            "LEFT JOIN deliveries d USING(order_id) WHERE o.order_id=?",
            (order_id,)).fetchone()
        if row is None:
            raise NotFoundError(f"No order with id {order_id}.")
        return row

    def update_status(self, order_id, status):
        """Save a new status for an order."""
        with self.conn:
            self.conn.execute("UPDATE orders SET status=? WHERE order_id=?",
                              (status, order_id))

    def cancel_and_restock(self, order_id):
        """Mark CANCELLED and put the items back in stock, together."""
        with self.conn:
            self.conn.execute("UPDATE orders SET status='CANCELLED' WHERE order_id=?",
                              (order_id,))
            self.conn.execute(
                "UPDATE menu_items SET stock = stock + "
                "(SELECT quantity FROM order_items oi "
                " WHERE oi.order_id=? AND oi.item_id=menu_items.item_id) "
                "WHERE item_id IN (SELECT item_id FROM order_items WHERE order_id=?)",
                (order_id, order_id))

    def list_orders(self):
        """Return a summary row for every order, oldest first."""
        return self.conn.execute(
            "SELECT o.order_id, c.name, o.created_at, o.order_type, o.status,"
            " o.total, p.method FROM orders o "
            "JOIN customers c USING(customer_id) JOIN payments p USING(order_id) "
            "ORDER BY o.order_id").fetchall()

    def kitchen_board(self):
        """Orders that are still being worked on, with their items and rider.

        Used by the web kitchen board. Returns a list of dictionaries, oldest
        first, each like:
            {"order_id": 4, "customer_name": "Joan", "order_type": "DELIVERY",
             "status": "PAID", "created_at": "2026-10-27T12:30:00",
             "address": "Ntinda", "rider_id": None, "rider_name": None,
             "items": [("Rolex", 2), ("Soda", 1)]}
        Finished orders (DELIVERED, CANCELLED) are left out.
        """
        rows = self.conn.execute(
            "SELECT o.order_id, c.name AS customer_name, o.order_type, o.status,"
            " o.created_at, d.address, d.rider_id, r.name AS rider_name "
            "FROM orders o JOIN customers c USING(customer_id) "
            "LEFT JOIN deliveries d USING(order_id) "
            "LEFT JOIN riders r ON r.rider_id = d.rider_id "
            "WHERE o.status IN ('PAID','PREPARING','READY','OUT_FOR_DELIVERY') "
            "ORDER BY o.order_id").fetchall()
        board = []
        for row in rows:
            order = dict(row)                       # sqlite Row -> normal dictionary
            order["items"] = [(l["name"], l["quantity"]) for l in self.conn.execute(
                "SELECT m.name, oi.quantity FROM order_items oi "
                "JOIN menu_items m USING(item_id) WHERE oi.order_id=?",
                (row["order_id"],))]
            board.append(order)
        return board

    def close(self):
        """Close the database connection (the web app does this after each request)."""
        self.conn.close()

    def load_receipt_data(self, order_id):
        """Gather everything a receipt needs into a plain dictionary."""
        head = self.conn.execute(
            "SELECT o.order_type, o.delivery_fee, o.total, o.vat_amount, c.name,"
            " p.method, r.receipt_no, r.fiscal_ref, r.issued_at FROM orders o "
            "JOIN customers c USING(customer_id) JOIN payments p USING(order_id) "
            "JOIN receipts r USING(order_id) WHERE o.order_id=?", (order_id,)).fetchone()
        if head is None:
            raise NotFoundError(f"No receipt for order {order_id}.")
        lines = self.conn.execute(
            "SELECT m.name, oi.quantity, oi.unit_price FROM order_items oi "
            "JOIN menu_items m USING(item_id) WHERE oi.order_id=?", (order_id,)).fetchall()
        return {"order_type": head["order_type"], "delivery_fee": head["delivery_fee"],
                "total": head["total"], "vat_amount": head["vat_amount"],
                "customer_name": head["name"], "payment_method": head["method"],
                "receipt_no": head["receipt_no"], "fiscal_ref": head["fiscal_ref"],
                "issued_at": head["issued_at"],
                "lines": [(l["name"], l["quantity"], l["unit_price"]) for l in lines]}
