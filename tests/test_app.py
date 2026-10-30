"""Automated tests: each test is a tiny experiment that proves ONE rule.

Run:  python -m unittest discover -s tests -t .      (from the project folder)

How to read a test:  setUp() builds a fresh temporary database before every
test; then each test_... method does something and uses assertEqual /
assertRaises to state what MUST happen.
"""
import unittest

from app import config
from app.database import Database
from app.exceptions import (InvalidDataError, InvalidStatusError, OutOfStockError,
                            PaymentError, PermissionDeniedError)
from app.models import Drink, Meal, MenuItem, next_status, vat_included_in
from app.payments import CashPayment, MobileMoneyPayment
from app.reports import SalesReport, moving_average
from app.security import hash_pin, verify_pin
from app.services import OrderService
from app.validators import mask_phone, normalise_ug_phone

PHONE = "0700123456"


class TestValidators(unittest.TestCase):
    def test_phone_formats_become_one_standard(self):
        for text in ("0700123456", "+256 700 123 456", "256700123456", "0700-123-456"):
            self.assertEqual(normalise_ug_phone(text), "256700123456")

    def test_bad_phones_rejected(self):
        for text in ("12345", "0300123456", "+254700123456", "abc"):
            with self.assertRaises(InvalidDataError):
                normalise_ug_phone(text)

    def test_mask(self):
        self.assertEqual(mask_phone("256700123456"), "2567*****456")


class TestModels(unittest.TestCase):
    def test_abstract_class_cannot_be_created(self):               # [OOP 1]
        with self.assertRaises(TypeError):
            MenuItem(1, "x", 100, 1)

    def test_encapsulation_blocks_bad_price(self):                 # [OOP 2]
        with self.assertRaises(InvalidDataError):
            Meal(1, "Rice", -5, 10)
        with self.assertRaises(InvalidDataError):
            Meal(1, "Rice", 100.5, 10)          # shillings must be whole numbers

    def test_inheritance_and_polymorphism(self):                   # [OOP 3, 4]
        meal, drink = Meal(1, "Rice", 100, 1), Drink(2, "Soda", 100, 1)
        self.assertIsInstance(meal, MenuItem)
        self.assertEqual((meal.prep_minutes(), drink.prep_minutes()), (15, 2))

    def test_vat_is_taken_out_of_the_price(self):
        self.assertEqual(vat_included_in(11800), 1800)             # at 18%

    def test_status_flow_differs_by_order_type(self):
        self.assertEqual(next_status("READY", "PICKUP"), "DELIVERED")
        self.assertEqual(next_status("READY", "DELIVERY"), "OUT_FOR_DELIVERY")
        with self.assertRaises(InvalidStatusError):
            next_status("DELIVERED", "PICKUP")


class TestSecurity(unittest.TestCase):
    def test_pin_hash_and_verify(self):
        hashed, salt = hash_pin("1234")
        # A secure hash is unrelated to the PIN.  Do not use ``assertNotIn``:
        # any four characters can appear by chance inside a long hash.
        self.assertNotEqual("1234", hashed)
        self.assertTrue(verify_pin("1234", hashed, salt))
        self.assertFalse(verify_pin("9999", hashed, salt))


class Base(unittest.TestCase):
    """Shared set-up: fresh database, a manager, a cashier, a few items."""

    def setUp(self):
        self.db = Database(":memory:")
        self.manager = self.db.add_staff("boss", "manager", "1234")
        self.cashier = self.db.add_staff("ann", "cashier", "0000")
        self.rice = self.db.add_menu_item(Meal(None, "Rice", 10000, 5), "meal")
        self.soda = self.db.add_menu_item(Drink(None, "Soda", 2000, 5), "drink")
        self.rider_id = self.db.add_rider("Moses", "0750111222")
        self.service = OrderService(self.db, self.cashier)

    def order(self, lines=None, payment=None, **kwargs):
        return self.service.place_order(
            "Joan", PHONE, True, lines or [(self.rice.item_id, 1)],
            payment or CashPayment(10**6), **kwargs)


class TestOrdering(Base):
    def test_pickup_order_totals_stock_vat(self):
        order = self.order([(self.rice.item_id, 2), (self.soda.item_id, 1)])
        self.assertEqual(order.total, 22000)
        self.assertEqual(order.vat_amount, vat_included_in(22000))
        self.assertEqual(self.db.get_menu_item(self.rice.item_id).stock, 3)

    def test_delivery_adds_fee_and_needs_address(self):
        with self.assertRaises(InvalidDataError):
            self.order(order_type="DELIVERY", address="")
        order = self.order(order_type="DELIVERY", address="Ntinda")
        self.assertEqual(order.total, 10000 + config.DELIVERY_FEE)

    def test_consent_is_required(self):
        with self.assertRaises(InvalidDataError):
            self.service.place_order("Joan", PHONE, False, [(self.rice.item_id, 1)],
                                     CashPayment(10**6))
        self.assertEqual(self.db.list_orders(), [])

    def test_same_customer_different_phone_format_is_one_customer(self):
        self.order()
        self.service.place_order("Joan", "+256700123456", True,
                                 [(self.soda.item_id, 1)], CashPayment(10**6))
        count = self.db.conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
        self.assertEqual(count, 1)

    def test_out_of_stock_including_repeated_lines(self):
        with self.assertRaises(OutOfStockError):
            self.order([(self.rice.item_id, 3), (self.rice.item_id, 3)])   # 6 > 5

    def test_failed_payment_saves_nothing(self):
        with self.assertRaises(PaymentError):
            self.order(payment=CashPayment(1))
        self.assertEqual(self.db.list_orders(), [])
        self.assertEqual(self.db.conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0], 0)
        self.assertEqual(self.db.get_menu_item(self.rice.item_id).stock, 5)

    def test_mobile_money_providers(self):
        for provider, method in (("mtn", "mtn_momo"), ("airtel", "airtel_money")):
            pay = MobileMoneyPayment(provider, PHONE, 50000)
            self.order(payment=pay)
            self.assertEqual(pay.method_name, method)
        with self.assertRaises(PaymentError):
            self.order(payment=MobileMoneyPayment("mtn", PHONE, 5))


class TestWorkflow(Base):
    def test_pickup_flow_and_cancel_rules(self):
        oid = self.order().order_id
        self.assertEqual(self.service.advance_order(oid), "PREPARING")
        with self.assertRaises(InvalidStatusError):           # cooking started
            self.service.cancel_order(oid)

    def test_cancel_returns_stock(self):
        oid = self.order([(self.rice.item_id, 2)]).order_id
        self.service.cancel_order(oid)
        self.assertEqual(self.db.get_menu_item(self.rice.item_id).stock, 5)

    def test_delivery_needs_rider_before_leaving(self):
        oid = self.order(order_type="DELIVERY", address="Kololo").order_id
        self.service.advance_order(oid)       # PREPARING
        self.service.advance_order(oid)       # READY
        with self.assertRaises(InvalidStatusError):
            self.service.advance_order(oid)   # no rider yet
        self.service.assign_rider(oid, self.rider_id)
        self.assertEqual(self.service.advance_order(oid), "OUT_FOR_DELIVERY")
        self.assertEqual(self.service.advance_order(oid), "DELIVERED")

    def test_rider_cannot_be_assigned_to_pickup(self):
        oid = self.order().order_id
        with self.assertRaises(InvalidDataError):
            self.service.assign_rider(oid, self.rider_id)


class TestReceiptAndPrivacy(Base):
    def test_receipt_contents(self):
        oid = self.order().order_id
        text = self.service.receipt_text(oid)
        self.assertIn("RCT-", text)
        self.assertIn("incl. VAT", text)
        self.assertIn("NOT submitted to URA", text)

    def test_anonymise_keeps_orders_but_removes_personal_data(self):
        self.order()
        OrderService(self.db, self.manager).anonymise_customer(PHONE)
        row = self.db.conn.execute("SELECT name, phone, consent FROM customers").fetchone()
        self.assertEqual((row["name"], row["consent"]), ("ANONYMISED", 0))
        self.assertTrue(row["phone"].startswith("ANON-"))
        self.assertEqual(len(self.db.list_orders()), 1)

    def test_cashier_cannot_anonymise_or_see_reports(self):
        with self.assertRaises(PermissionDeniedError):
            self.service.anonymise_customer(PHONE)
        with self.assertRaises(PermissionDeniedError):
            SalesReport(self.db, self.cashier).total_revenue()


class TestLoginAndReports(Base):
    def test_login(self):
        self.assertEqual(self.db.login("boss", "1234").role, "manager")
        with self.assertRaises(PermissionDeniedError):
            self.db.login("boss", "0000")
        with self.assertRaises(PermissionDeniedError):
            self.db.login("nobody", "1234")

    def test_report_excludes_cancelled(self):
        self.order([(self.soda.item_id, 3)])                       # 6,000
        cancelled = self.order([(self.rice.item_id, 1)]).order_id  # 10,000
        self.service.cancel_order(cancelled)
        report = SalesReport(self.db, self.manager)
        self.assertEqual(report.total_revenue(), 6000)
        self.assertEqual(report.best_sellers(1), [("Soda", 3)])
        self.assertEqual(report.revenue_by_payment_method(), [("cash", 6000)])

    # ----- analytics: data-driven decisions
    def test_moving_average_uses_only_recent_values(self):
        self.assertEqual(moving_average([10, 20, 30, 40], 2), 35.0)
        self.assertEqual(moving_average([], 7), 0.0)

    def test_forecast_is_average_of_recent_days(self):
        self.order([(self.soda.item_id, 3)])                       # 6,000 on one day
        report = SalesReport(self.db, self.manager)
        self.assertEqual(report.forecast_revenue(), 6000)
        self.assertEqual(report.forecast_revenue(days_ahead=2), 12000)

    def test_stock_alert_estimates_days_left(self):
        self.order([(self.soda.item_id, 3)])
        alerts = {a["name"]: a for a in SalesReport(self.db, self.manager).stock_alerts()}
        soda = alerts[self.soda.name]
        self.assertEqual(soda["units_per_day"], 3.0)
        self.assertEqual(soda["days_left"], round(self.db.get_menu_item(self.soda.item_id).stock / 3, 1))

    def test_low_stock_item_is_flagged_first(self):
        self.order([(self.soda.item_id, 3)])
        alerts = SalesReport(self.db, self.manager).stock_alerts()
        levels = [a["level"] for a in alerts]
        self.assertEqual(levels, sorted(levels, key=lambda x: x != "LOW"))   # LOW before OK

    def test_cashier_cannot_see_forecast(self):
        with self.assertRaises(PermissionDeniedError):
            SalesReport(self.db, self.cashier).stock_alerts()


if __name__ == "__main__":
    unittest.main()
