"""models.py : THE OBJECTS OF THE SYSTEM  (read this file first)

A "model" is a class that represents a real-world thing:

    MenuItem (abstract) --> Meal, Drink, Dessert     things we sell
    Customer                                         a person who orders
    OrderItem                                        one line on an order
    Order                                            the whole basket

Tags like [OOP 1] mark where a core OOP principle is demonstrated. Search
for them to jump straight to the lesson.
"""
# Standard library: ships with Python, nothing to install.
from abc import ABC, abstractmethod   # tools for making abstract classes
from datetime import datetime         # the current date and time

# Our own files. A leading dot means "this same folder (app)", so
# "from .models import X" reads "from app/models.py take X".
from . import config                  # settings such as VAT rate and delivery fee
from .exceptions import InvalidDataError, InvalidStatusError, OutOfStockError
from .validators import check_text, check_whole_ugx, mask_phone, normalise_ug_phone


# ---------------------------------------------------------------------------
# MENU ITEMS
# ---------------------------------------------------------------------------
class MenuItem(ABC):
    """[OOP 1: ABSTRACTION]
    MenuItem describes what ANY item must have (name, price, stock, a
    preparation time) without deciding how long a particular item takes.
    It is abstract, so MenuItem(...) alone is an error: you can only create
    a concrete child such as Meal or Drink."""

    def __init__(self, item_id, name, price, stock):
        """Create an item. Invalid values raise InvalidDataError."""
        self.item_id = item_id
        self.name = check_text(name, "Item name")
        self.price = price                      # goes through the setter below
        if not isinstance(stock, int) or stock < 0:
            raise InvalidDataError("Stock must be a whole number, zero or more.")
        self._stock = stock                     # leading "_" = private, use methods

    # [OOP 2: ENCAPSULATION]
    # item.price looks like a normal attribute, but every assignment passes
    # through this setter, so an invalid price can never be stored.
    @property
    def price(self):
        """The item's price in whole UGX."""
        return self._price

    @price.setter
    def price(self, value):
        """Check the new price, then store it (the only way to change a price)."""
        self._price = check_whole_ugx(value, "Price")

    @property
    def stock(self):
        # Read-only: no setter. Stock only goes down through reduce_stock().
        """Units left. Read-only from outside the class."""
        return self._stock

    def reduce_stock(self, quantity):
        """The ONE door through which stock decreases."""
        if not isinstance(quantity, int) or quantity <= 0:
            raise InvalidDataError("Quantity must be a whole number of at least 1.")
        if quantity > self._stock:
            raise OutOfStockError(f"Only {self._stock} x {self.name} left.")
        self._stock -= quantity

    def set_stock(self, quantity):
        """Correct a physical stock count after a manager verifies it."""
        if not isinstance(quantity, int) or quantity < 0:
            raise InvalidDataError("Stock must be a whole number, zero or more.")
        self._stock = quantity

    @abstractmethod
    def prep_minutes(self):
        """Every child class MUST provide its own version."""

    def describe(self):
        """Shared by all children. self.prep_minutes() runs the CHILD's
        version, whichever type this object really is (see [OOP 4])."""
        return f"{self.name} - UGX {self.price:,} (ready in {self.prep_minutes()} min)"


class Meal(MenuItem):
    """[OOP 3: INHERITANCE] A Meal "is a" MenuItem: it inherits everything
    and only adds what is different."""

    def prep_minutes(self):
        # [OOP 4: POLYMORPHISM] same method name in every child, different answer.
        """A cooked meal takes 15 minutes."""
        return 15


class Drink(MenuItem):
    """A drink: quick to prepare."""

    def prep_minutes(self):
        """A drink takes 2 minutes."""
        return 2


class Dessert(MenuItem):
    """A dessert: a few minutes to prepare."""

    def prep_minutes(self):
        """A dessert takes 5 minutes."""
        return 5


# Lets the database turn the text "meal" back into the class Meal.
ITEM_TYPES = {"meal": Meal, "drink": Drink, "dessert": Dessert}


# ---------------------------------------------------------------------------
# CUSTOMER
# ---------------------------------------------------------------------------
class Customer:
    """A person who orders. If a Customer object exists, it is valid."""

    def __init__(self, name, phone, consent, customer_id=None):
        """Check name, phone and consent, then create the customer."""
        self.name = check_text(name, "Customer name")
        self.phone = normalise_ug_phone(phone)         # one standard format
        # DATA PROTECTION: we only keep personal data with the person's
        # agreement. The cashier must confirm the customer said yes.
        if consent is not True:
            raise InvalidDataError(
                "Customer consent to store their name and phone is required.")
        self.consent = True
        self.customer_id = customer_id

    @property
    def masked_phone(self):
        """The phone number with its middle hidden, safe to show on screen."""
        return mask_phone(self.phone)


# ---------------------------------------------------------------------------
# ORDER STATUS WORKFLOW
# ---------------------------------------------------------------------------
# An order moves along a fixed path. Pickup orders skip OUT_FOR_DELIVERY.
PICKUP_FLOW = ["NEW", "PAID", "PREPARING", "READY", "DELIVERED"]
DELIVERY_FLOW = ["NEW", "PAID", "PREPARING", "READY", "OUT_FOR_DELIVERY", "DELIVERED"]
CANCELLABLE = {"NEW", "PAID"}            # once cooking starts, no cancelling


def next_status(current, order_type):
    """Return the status that follows `current`, or raise an error."""
    flow = DELIVERY_FLOW if order_type == "DELIVERY" else PICKUP_FLOW
    if current not in flow or current == flow[-1]:
        raise InvalidStatusError(f"A {current} order cannot move forward.")
    return flow[flow.index(current) + 1]


def vat_included_in(total):
    """How much VAT is INSIDE a VAT-inclusive total.

    Example at 18%: a total of 11,800 contains 1,800 VAT, because
    11,800 = 10,000 net + 1,800 VAT, and 11,800 x 18 / 118 = 1,800.
    Rounded to whole shillings.
    """
    rate = config.VAT_RATE_PERCENT
    return round(total * rate / (100 + rate))


# ---------------------------------------------------------------------------
# ORDER ITEM AND ORDER
# ---------------------------------------------------------------------------
class OrderItem:
    """One line: which item, how many, at what price."""

    def __init__(self, item, quantity):
        """Create a line; quantity must be a whole number of 1 or more."""
        if not isinstance(quantity, int) or quantity <= 0:
            raise InvalidDataError("Quantity must be a whole number of at least 1.")
        self.item = item
        self.quantity = quantity
        self.unit_price = item.price      # SNAPSHOT: later menu price changes
                                          # must not alter this old order.

    @property
    def subtotal(self):
        """Unit price multiplied by quantity for this line."""
        return self.unit_price * self.quantity


class Order:
    """[OOP: COMPOSITION] An Order HAS many OrderItems ("has-a"), unlike
    inheritance which is "is-a"."""

    def __init__(self, customer, order_type="PICKUP", delivery_address=""):
        """Start an empty order. Delivery orders need an address and add the fee."""
        if order_type not in config.ORDER_TYPES:
            raise InvalidDataError(f"Order type must be one of {config.ORDER_TYPES}.")
        if order_type == "DELIVERY" and not delivery_address.strip():
            raise InvalidDataError("A delivery order needs a delivery address.")
        self.order_id = None              # the database assigns this when saved
        self.customer = customer
        self.order_type = order_type
        self.delivery_address = delivery_address.strip()
        self.delivery_fee = config.DELIVERY_FEE if order_type == "DELIVERY" else 0
        self.created_at = datetime.now()
        self.status = "NEW"
        self.receipt_no = None            # filled in when the order is saved
        self._items = []

    @property
    def items(self):
        """A read-only tuple of the order's lines."""
        return tuple(self._items)         # read-only copy

    def add_item(self, item, quantity):
        """Reserve stock and add a line. Only allowed while the order is NEW."""
        if self.status != "NEW":
            raise InvalidStatusError("A paid order cannot be changed.")
        item.reduce_stock(quantity)       # may raise OutOfStockError
        self._items.append(OrderItem(item, quantity))

    @property
    def subtotal(self):
        """Sum of all lines, before the delivery fee."""
        return sum(line.subtotal for line in self._items)

    @property
    def total(self):
        """What the customer pays: items plus delivery fee."""
        return self.subtotal + self.delivery_fee

    @property
    def vat_amount(self):
        """The VAT contained inside the total (see vat_included_in)."""
        return vat_included_in(self.total)

    def mark_paid(self):
        """Move the order from NEW to PAID."""
        if self.status != "NEW":
            raise InvalidStatusError("Only a NEW order can be marked paid.")
        self.status = "PAID"
