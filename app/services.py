"""Business workflows.

This is the best file to read after ``models.py``.  It describes what staff
can do; models hold the rules and ``database.py`` does the saving.
"""
from .exceptions import InvalidDataError, InvalidStatusError
from .models import CANCELLABLE, Customer, Order, next_status
from .receipt import Receipt


class OrderService:
    """Actions available to the current staff member."""

    def __init__(self, db, staff):
        """Keep the two collaborators needed by every action."""
        self.db = db
        self.staff = staff

    def _build_order(self, name, phone, consent, lines, order_type, address):
        """Validate order details and reserve stock in memory.

        Nothing has been written to the database at this point.  Reusing the
        same item object for repeated lines makes its stock check accurate.
        """
        if not lines:
            raise InvalidDataError("Choose at least one item.")

        order = Order(Customer(name, phone, consent), order_type, address)
        menu_items = {}
        for item_id, quantity in lines:
            item = menu_items.get(item_id)
            if item is None:
                item = self.db.get_menu_item(item_id)
                if item is None:
                    raise InvalidDataError(f"No menu item with id {item_id}.")
                menu_items[item_id] = item
            order.add_item(item, quantity)
        return order

    def place_order(self, name, phone, consent, lines, payment,
                    order_type="PICKUP", address=""):
        """Take payment, then save a complete order.

        The sequence is intentional: validate → reserve stock in memory →
        pay → save.  If validation or payment fails, no order is stored.
        """
        self.staff.require("place_order")
        order = self._build_order(name, phone, consent, lines, order_type, address)

        # Every payment type has pay(), so this line works for cash and MoMo.
        reference = payment.pay(order.total)
        order.customer = self.db.find_or_create_customer(order.customer)
        order.mark_paid()
        return self.db.save_order(order, self.staff, payment.method_name,
                                  order.total, reference)

    def advance_order(self, order_id):
        """Move an order to its next kitchen or delivery status."""
        self.staff.require("advance_order")
        row = self.db.get_order_row(order_id)
        new_status = next_status(row["status"], row["order_type"])
        # A delivery cannot leave until a rider has been chosen.
        if new_status == "OUT_FOR_DELIVERY" and row["rider_id"] is None:
            raise InvalidStatusError("Assign a rider before sending the order out.")
        self.db.update_status(order_id, new_status)
        return new_status

    def cancel_order(self, order_id):
        """Cancel an order that has not started cooking and return its stock."""
        self.staff.require("cancel_order")
        row = self.db.get_order_row(order_id)
        if row["status"] not in CANCELLABLE:
            raise InvalidStatusError(
                f"A {row['status']} order can no longer be cancelled.")
        self.db.cancel_and_restock(order_id)

    def assign_rider(self, order_id, rider_id):
        """Choose which rider will deliver an order."""
        self.staff.require("assign_rider")
        self.db.assign_rider(order_id, rider_id)

    def receipt_text(self, order_id):
        """Return the printable receipt for an order."""
        self.staff.require("view_receipt")
        return Receipt(self.db.load_receipt_data(order_id)).render()

    def add_menu_item(self, item, kind):
        """Add an item to the menu (manager only)."""
        self.staff.require("add_menu_item")
        return self.db.add_menu_item(item, kind)

    def update_menu_price(self, item_id, price):
        """Change a live menu price; past order receipts keep their own price."""
        self.staff.require("edit_menu_price")
        item = self.db.get_menu_item(item_id)
        if item is None:
            raise InvalidDataError("That menu item no longer exists.")
        # Reuse the model setter so a service cannot save an invalid UGX price.
        item.price = price
        self.db.update_menu_price(item.item_id, item.price)
        return item

    def update_menu_stock(self, item_id, stock):
        """Correct stock so the dashboard coverage estimate can recalculate."""
        self.staff.require("adjust_menu_stock")
        item = self.db.get_menu_item(item_id)
        if item is None:
            raise InvalidDataError("That menu item no longer exists.")
        # This is a physical count correction, not a customer order reduction.
        item.set_stock(stock)
        self.db.update_menu_stock(item.item_id, item.stock)
        return item

    def delete_menu_item(self, item_id):
        """Remove an unused menu item (manager only)."""
        self.staff.require("delete_menu_item")
        return self.db.delete_menu_item(item_id)

    def add_staff(self, username, role, pin):
        """Create a staff account (manager only)."""
        self.staff.require("manage_staff")
        return self.db.add_staff(username, role, pin)

    def reset_staff_pin(self, staff_id, pin):
        """Give a staff member a new PIN (manager only)."""
        self.staff.require("manage_staff")
        self.db.reset_staff_pin(staff_id, pin)

    def delete_staff(self, staff_id):
        """Remove an unused staff account (manager only)."""
        self.staff.require("manage_staff")
        # A manager must not accidentally remove the account used in this session.
        if staff_id == self.staff.staff_id:
            raise InvalidDataError("You cannot remove the account you are currently using.")
        return self.db.delete_staff(staff_id)

    def anonymise_customer(self, phone):
        """Erase a customer's name and phone on request (manager only)."""
        self.staff.require("anonymise_customer")
        self.db.anonymise_customer(phone)
