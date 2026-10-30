"""validators.py : SMALL CHECKING FUNCTIONS (Uganda-aware)

Every function either returns a clean value or raises InvalidDataError.
Keeping them here means the rules are written once and reused everywhere.
"""
# Standard library: ships with Python, nothing to install.
import re   # regular expressions: pattern matching for text such as phone numbers

# Our own files. A leading dot means "this same folder (app)", so
# "from .models import X" reads "from app/models.py take X".
from .exceptions import InvalidDataError


def check_text(value, field="Value"):
    """Text must not be empty. Returns the text with spaces trimmed."""
    if not isinstance(value, str) or not value.strip():
        raise InvalidDataError(f"{field} cannot be empty.")
    return value.strip()


def check_whole_ugx(value, field="Amount"):
    """Money must be a positive WHOLE number of shillings (e.g. 3000).

    We reject 3000.5 on purpose: the shilling has no usable decimals, and
    whole numbers avoid the rounding errors floats cause (0.1 + 0.2 != 0.3).
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise InvalidDataError(f"{field} must be a whole number of shillings.")
    if value <= 0:
        raise InvalidDataError(f"{field} must be greater than zero.")
    return value


def normalise_ug_phone(text):
    """Convert any common way of writing a Ugandan mobile number into ONE
    standard form: 256 followed by 9 digits, starting with 7.

        0700123456       -> 256700123456
        +256 700 123 456 -> 256700123456
        256700123456     -> 256700123456

    Why one standard form? So the same customer is never stored twice just
    because one cashier typed 07... and another typed +256...
    """
    digits = re.sub(r"[\s\-()]", "", str(text))      # remove spaces, dashes, brackets
    digits = digits.lstrip("+")                      # remove a leading +
    if digits.startswith("0"):                       # local format 07xx...
        digits = "256" + digits[1:]
    if not re.fullmatch(r"2567\d{8}", digits):       # 256 + 7 + 8 more digits
        raise InvalidDataError(
            "Phone must be a Ugandan mobile number such as 0700123456 or +256700123456.")
    return digits


def mask_phone(phone):
    """Hide the middle of a number when showing it on screen: 2567****456.
    Showing less personal data is a simple data-protection habit."""
    return phone[:4] + "*" * (len(phone) - 7) + phone[-3:]
