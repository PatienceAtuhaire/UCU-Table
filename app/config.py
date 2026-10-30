"""config.py : SETTINGS IN ONE PLACE

Business rules that may change (tax rate, delivery fee) live here, not buried
inside other code. To change the delivery fee you edit ONE line in ONE file.

IMPORTANT: confirm the tax figures and your business details with the Uganda
Revenue Authority (URA) before using them in a real business. They are
learning values.
"""

CURRENCY = "UGX"

# Value Added Tax, in percent. Menu prices already INCLUDE VAT (the usual way
# restaurants display prices), so VAT is calculated OUT of the price.
VAT_RATE_PERCENT = 18

# Flat fee added to every delivery order.
DELIVERY_FEE = 3000

# Shown on receipts. Replace with your real details.
# Client-facing branding. These values can be replaced in one place when the
# institution is onboarded; no code or database migration is needed.
BUSINESS_NAME = "UCU Table"
BUSINESS_TAGLINE = "Smarter food service for campus life"
BUSINESS_TIN = "DEMO-TIN-000"         # Never present this as a real TIN.
BUSINESS_ADDRESS = "Mukono, Uganda"
BUSINESS_PHONE = "+256 700 000 000"
BUSINESS_EMAIL = "hello@ucutable.demo"

# Names of the two kinds of order.
ORDER_TYPES = ("PICKUP", "DELIVERY")

# Analytics settings (used by reports.py).
LOW_STOCK_LEVEL = 10        # an item at or below this many units is flagged LOW
FORECAST_WINDOW_DAYS = 7    # the forecast averages the most recent N selling days
