"""tests/test_web.py : tests for the Flask web interface.

Flask's test client pretends to be a browser, so no server needs to run.
Each test gets its own temporary database file (not ":memory:", because the web
app opens a fresh connection per request and each would see an empty memory DB).
These tests are skipped automatically if Flask is not installed.
"""
import tempfile
import unittest
from pathlib import Path

try:
    from web import create_app
    HAVE_FLASK = True
except ImportError:                      # Flask missing: console app still works
    HAVE_FLASK = False


@unittest.skipUnless(HAVE_FLASK, "Flask is not installed (pip install -r requirements.txt)")
class WebTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = create_app(Path(self.tmp.name) / "test.db")
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

    def tearDown(self):
        self.tmp.cleanup()

    # ----- helpers
    def token(self):
        """Put a known CSRF token in the session and return it."""
        with self.client.session_transaction() as sess:
            sess["csrf"] = "test-token"
        return "test-token"

    def login(self, username="manager", pin="1234"):
        return self.client.post("/login", data={"username": username, "pin": pin,
                                                "csrf_token": self.token()})

    def post(self, url, data=None):
        data = dict(data or {})
        data["csrf_token"] = self.token()
        return self.client.post(url, data=data)

    def order_data(self, **extra):
        data = {"name": "Amina", "phone": "0700123456", "consent": "yes",
                "order_type": "PICKUP", "payment": "cash", "cash_given": "100000",
                "qty_1": "1"}
        data.update(extra)
        return data

    def place_order(self, **extra):
        return self.post("/order", self.order_data(**extra))


class TestAccess(WebTestCase):
    def test_pages_require_login(self):
        response = self.client.get("/order")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])

    def test_login_success_and_failure(self):
        self.assertEqual(self.login("manager", "9999").status_code, 401)
        self.assertEqual(self.login().status_code, 302)
        self.assertEqual(self.client.get("/order").status_code, 200)

    def test_post_without_csrf_token_is_rejected(self):
        response = self.client.post("/login", data={"username": "manager", "pin": "1234"})
        self.assertEqual(response.status_code, 400)

    def test_cashier_cannot_open_manager_pages(self):
        self.login("cashier", "0000")
        self.assertEqual(self.client.get("/dashboard").status_code, 403)
        self.assertEqual(self.client.get("/admin").status_code, 403)
        self.assertEqual(self.client.get("/kitchen").status_code, 200)

    def test_manager_can_open_manager_pages(self):
        self.login()
        self.assertEqual(self.client.get("/dashboard").status_code, 200)
        self.assertEqual(self.client.get("/admin").status_code, 200)

    def test_manager_can_change_a_menu_price(self):
        self.login()
        response = self.post("/admin/menu/1/price", {"price": "3500"})
        self.assertEqual(response.status_code, 302)
        self.assertIn(b"3,500", self.client.get("/admin").data)

    def test_manager_can_correct_stock_for_a_new_estimate(self):
        self.login()
        response = self.post("/admin/menu/1/stock", {"stock": "25"})
        self.assertEqual(response.status_code, 302)
        self.assertIn(b"25", self.client.get("/admin").data)

    def test_cashier_cannot_change_a_menu_price(self):
        self.login("cashier", "0000")
        self.assertEqual(self.post("/admin/menu/1/price", {"price": "3500"}).status_code, 403)
        self.assertEqual(self.post("/admin/menu/1/stock", {"stock": "25"}).status_code, 403)

    def test_manager_can_remove_an_unused_menu_item(self):
        self.login()
        response = self.post("/admin/menu/1/delete")
        self.assertEqual(response.status_code, 302)
        self.assertNotIn(b'data-label="Name">Rolex', self.client.get("/admin").data)

    def test_ordered_menu_item_cannot_be_removed(self):
        self.login()
        self.post("/order", self.order_data())
        self.post("/admin/menu/1/delete")
        self.assertIn(b"cannot be deleted", self.client.get("/admin").data)

    def test_manager_can_add_reset_and_remove_an_unused_staff_account(self):
        self.login()
        self.post("/admin/staff", {"username": "sam", "role": "cashier", "pin": "1234"})
        self.assertIn(b"sam", self.client.get("/admin").data)
        self.post("/admin/staff/3/pin", {"pin": "4321"})
        self.client.post("/logout", data={"csrf_token": self.token()})
        self.assertEqual(self.login("sam", "4321").status_code, 302)
        self.login()  # switch back to the manager
        self.post("/admin/staff/3/delete")
        self.assertNotIn(b'data-label="Username">sam', self.client.get("/admin").data)

    def test_manager_can_download_a_backup(self):
        self.login()
        response = self.post("/admin/backup")
        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment", response.headers["Content-Disposition"])

    def test_security_headers_and_static_css(self):
        self.login()
        response = self.client.get("/order")
        self.assertIn("default-src 'self'", response.headers["Content-Security-Policy"])
        self.assertEqual(self.client.get("/static/css/style.css").status_code, 200)


class TestOrdering(WebTestCase):
    def test_pickup_order_shows_receipt(self):
        self.login()
        response = self.place_order()
        self.assertEqual(response.status_code, 302)
        page = self.client.get(response.headers["Location"])
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"RCT-", page.data)
        self.assertIn(b"Not submitted to URA", page.data)

    def test_missing_consent_is_refused_and_nothing_saved(self):
        self.login()
        data = self.order_data()
        del data["consent"]
        response = self.post("/order", data)
        self.assertEqual(response.status_code, 422)
        self.assertIn(b"Amina", response.data)            # the form keeps what was typed
        self.assertIn(b"No orders yet", self.client.get("/orders").data)

    def test_name_is_escaped_not_run_as_html(self):
        self.login()
        response = self.place_order(name="<script>alert(1)</script>")
        page = self.client.get(response.headers["Location"])
        self.assertNotIn(b"<script>alert(1)</script>", page.data)
        self.assertIn(b"&lt;script&gt;", page.data)

    def test_empty_basket_is_refused(self):
        self.login()
        self.assertEqual(self.place_order(qty_1="0").status_code, 422)


class TestKitchen(WebTestCase):
    def test_order_moves_through_board(self):
        self.login()
        self.place_order()
        self.assertIn(b"Start cooking", self.client.get("/kitchen").data)
        self.post("/orders/1/advance")
        self.assertIn(b"Mark ready", self.client.get("/kitchen/board").data)

    def test_delivery_needs_rider_before_leaving(self):
        self.login()
        self.place_order(order_type="DELIVERY", address="Plot 5, Ntinda")
        self.post("/orders/1/advance")      # PREPARING
        self.post("/orders/1/advance")      # READY
        self.post("/orders/1/advance")      # refused: no rider
        self.assertNotIn(b"Mark delivered", self.client.get("/kitchen").data)
        self.post("/orders/1/rider", {"rider_id": "1"})
        self.post("/orders/1/advance")
        self.assertIn(b"Mark delivered", self.client.get("/kitchen").data)

    def test_cancel_removes_order_from_board(self):
        self.login()
        self.place_order()
        self.post("/orders/1/cancel")
        self.assertNotIn(b"Start cooking", self.client.get("/kitchen").data)


class TestDashboard(WebTestCase):
    def test_dashboard_shows_sales(self):
        self.login()
        self.place_order()
        page = self.client.get("/dashboard").data
        self.assertIn(b"Revenue", page)
        self.assertIn(b"Best sellers", page)

    def test_empty_dashboard_does_not_crash(self):
        self.login()
        self.assertIn(b"No sales yet", self.client.get("/dashboard").data)


if __name__ == "__main__":
    unittest.main()
