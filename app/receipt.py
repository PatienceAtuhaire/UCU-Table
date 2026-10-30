"""receipt.py : THE TAX RECEIPT (EFRIS-READY, but only SIMULATED)

In Uganda, VAT-registered businesses and a growing list of sectors must issue
receipts through the Uganda Revenue Authority's EFRIS e-invoicing system. This
learning project does NOT connect to URA. Instead it:
  * numbers every receipt uniquely,
  * shows the VAT contained in the total,
  * creates a clearly labelled SIMULATED fiscal reference,
  * builds a dictionary (efris_style_payload) holding the same kind of data a
    real integration would send.

To go live you would register with URA, get approved credentials, and replace
simulated_fiscal_ref() with a call to the real system. Check current URA
rules first; they change.
"""
# Standard library: ships with Python, nothing to install.
import hashlib
from datetime import datetime

# Our own files. A leading dot means "this same folder (app)", so
# "from .models import X" reads "from app/models.py take X".
from . import config


def make_receipt_number(created_at, order_id):
    """RCT-20261027-000012 : date plus the order id. Unique because order ids are."""
    return f"RCT-{created_at:%Y%m%d}-{order_id:06d}"


def simulated_fiscal_ref(receipt_no):
    """A fake but repeatable reference. NOT issued by URA."""
    return "SIM-" + hashlib.sha256(receipt_no.encode()).hexdigest()[:12].upper()


class Receipt:
    """Builds printable text from the data the database returns."""

    def __init__(self, data):
        """Keep the receipt data (a dictionary built by the database)."""
        self.data = data          # dict produced by Database.load_receipt_data()

    def render(self):
        """Return the receipt as printable text."""
        d = self.data
        issued = datetime.fromisoformat(d["issued_at"])
        out = [
            "=" * 44,
            config.BUSINESS_NAME.center(44),
            config.BUSINESS_ADDRESS.center(44),
            f"TIN: {config.BUSINESS_TIN}".center(44),
            "=" * 44,
            f"Receipt : {d['receipt_no']}",
            f"Date    : {issued:%Y-%m-%d %H:%M}",
            f"Customer: {d['customer_name']}",
            f"Type    : {d['order_type']}",
            "-" * 44,
        ]
        for name, qty, unit in d["lines"]:
            out.append(f"{name:<20}{qty:>3} x {unit:>7,} = {qty * unit:>8,}")
        out.append("-" * 44)
        if d["delivery_fee"]:
            out.append(f"{'Delivery fee':<32}{d['delivery_fee']:>10,}")
        out.append(f"{'TOTAL (UGX)':<32}{d['total']:>10,}")
        out.append(f"{'incl. VAT ' + str(config.VAT_RATE_PERCENT) + '%':<32}{d['vat_amount']:>10,}")
        out.append(f"{'Paid by ' + d['payment_method']:<32}{'':>10}")
        out.append("-" * 44)
        out.append(f"Fiscal ref: {d['fiscal_ref']}")
        out.append("SIMULATED reference - NOT submitted to URA")
        return "\n".join(out)

    def efris_style_payload(self):
        """Illustrative data a real e-invoicing call would need. The field
        names here are OURS, not URA's official format."""
        d = self.data
        return {
            "seller_tin": config.BUSINESS_TIN,
            "receipt_no": d["receipt_no"],
            "issued_at": d["issued_at"],
            "currency": config.CURRENCY,
            "items": [{"name": n, "qty": q, "unit_price": u} for n, q, u in d["lines"]],
            "delivery_fee": d["delivery_fee"],
            "total": d["total"],
            "vat_rate_percent": config.VAT_RATE_PERCENT,
            "vat_amount": d["vat_amount"],
            "payment_method": d["payment_method"],
        }
