"""seed.py : STARTER DATA for the first run

Creates two demo staff accounts, a small menu and two riders, but only if the
database is empty, so running the program again never duplicates anything.

DEMO LOGINS (change them before any real use!):
    manager / 1234      cashier / 0000
"""
# Our own files. A leading dot means "this same folder (app)", so
# "from .models import X" reads "from app/models.py take X".
from .models import Dessert, Drink, Meal


def seed_if_empty(db):
    """Add demo staff, menu items and riders, but only where none exist yet."""
    if not db.has_staff():
        db.add_staff("manager", "manager", "1234")
        db.add_staff("cashier", "cashier", "0000")
    if not db.list_menu():
        db.add_menu_item(Meal(None, "Rolex", 3000, 100), "meal")
        db.add_menu_item(Meal(None, "Chicken & Rice", 12000, 50), "meal")
        db.add_menu_item(Drink(None, "Passion Juice", 3000, 80), "drink")
        db.add_menu_item(Drink(None, "Soda", 2000, 100), "drink")
        db.add_menu_item(Dessert(None, "Ice Cream", 4000, 40), "dessert")
    if not db.list_riders():
        db.add_rider("Moses", "0700111222")
        db.add_rider("Grace", "0750333444")
