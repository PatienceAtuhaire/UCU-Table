"""exceptions.py : THE APP'S OWN ERROR TYPES

Why not just use Python's ValueError? Because a clear name says WHAT went
wrong, and the screen code can show a friendly message for any of them.

OOP CONCEPT: INHERITANCE. Every error below "is an" AppError, so one line,
    except AppError:
catches all of them, while real bugs (typos etc.) still crash loudly.
"""


class AppError(Exception):
    """Parent of every error this application raises on purpose."""


class InvalidDataError(AppError):
    """Bad input: empty name, wrong phone format, negative price..."""


class OutOfStockError(AppError):
    """Asked for more units than are in stock."""


class PaymentError(AppError):
    """The payment was refused (not enough cash or balance)."""


class InvalidStatusError(AppError):
    """Tried to move an order to a status that is not allowed."""


class PermissionDeniedError(AppError):
    """The logged-in staff member is not allowed to do this action."""


class NotFoundError(AppError):
    """An id (order, rider, item...) does not exist."""
