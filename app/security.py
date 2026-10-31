"""security.py : WHO IS USING THE SYSTEM AND WHAT MAY THEY DO

Two ideas:
  1. AUTHENTICATION  - proving who you are (username + PIN).
  2. AUTHORISATION   - what you are allowed to do (cashier vs manager).

PINs are never stored. We store a salted hash: a one-way scramble. Even
someone who steals the database cannot read the PINs.
"""
# Standard library: ships with Python, nothing to install.
import hashlib   # one-way scrambling (hashing) of PINs
import hmac      # safe comparison of two secrets
import os        # random bytes for the salt

from .exceptions import InvalidDataError, PermissionDeniedError

# Which actions each role may perform. Adding a permission = one edit here.
CASHIER_ACTIONS = {"view_menu", "place_order", "view_orders", "advance_order",
                   "cancel_order", "assign_rider", "view_receipt"}
MANAGER_ACTIONS = CASHIER_ACTIONS | {"view_reports", "add_menu_item",
                                     "edit_menu_price", "delete_menu_item",
                                     "adjust_menu_stock",
                                     "manage_staff", "run_backup",
                                     "anonymise_customer"}
ROLE_PERMISSIONS = {"cashier": CASHIER_ACTIONS, "manager": MANAGER_ACTIONS}


def hash_pin(pin, salt=None):
    """Return (hash_hex, salt_hex). A new random salt is made if none is given.

    The salt makes two staff with the same PIN get different hashes."""
    if not (isinstance(pin, str) and pin.isdigit() and 4 <= len(pin) <= 8):
        raise InvalidDataError("PIN must be 4 to 8 digits.")
    salt_bytes = bytes.fromhex(salt) if salt else os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", pin.encode(), salt_bytes, 100_000)
    return digest.hex(), salt_bytes.hex()


def verify_pin(pin, stored_hash, salt):
    """True if the PIN matches. compare_digest avoids timing leaks."""
    try:
        candidate, _ = hash_pin(pin, salt)
    except InvalidDataError:
        return False
    return hmac.compare_digest(candidate, stored_hash)


class Staff:
    """The person currently logged in."""

    def __init__(self, username, role, staff_id=None):
        """Remember who is logged in. The role must be 'cashier' or 'manager'."""
        if role not in ROLE_PERMISSIONS:
            raise InvalidDataError(f"Unknown role: {role}")
        self.staff_id = staff_id
        self.username = username
        self.role = role

    def can(self, action):
        """True if this person's role allows the action."""
        return action in ROLE_PERMISSIONS[self.role]

    def require(self, action):
        """Stop with an error unless this person may do `action`."""
        if not self.can(action):
            raise PermissionDeniedError(
                f"A {self.role} is not allowed to do this ({action}).")
