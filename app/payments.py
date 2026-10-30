"""payments.py : WAYS TO PAY  (polymorphism in action)

The service needs to take a payment but should not care HOW the customer pays.
So every payment class offers the same method, pay(amount), and each one does
it its own way.

[OOP 1: ABSTRACTION]  Payment is the contract.
[OOP 3: INHERITANCE]  CashPayment and MobileMoneyPayment extend it.
[OOP 4: POLYMORPHISM] OrderService calls payment.pay(...) and the right
                      version runs, with no if/else on the payment type.
"""
# Standard library: ships with Python, nothing to install.
from abc import ABC, abstractmethod   # tools for making abstract classes

# Our own files. A leading dot means "this same folder (app)", so
# "from .models import X" reads "from app/models.py take X".
from .exceptions import InvalidDataError, PaymentError
from .validators import normalise_ug_phone


class Payment(ABC):
    """The contract (an abstract class) that every payment method must follow."""
    method_name = "unknown"        # saved in the database (payments.method)

    @abstractmethod
    def pay(self, amount):
        """Take `amount` UGX. Return a reference text, or raise PaymentError."""


class CashPayment(Payment):
    """The customer pays with cash at the counter or to the rider."""
    method_name = "cash"

    def __init__(self, cash_given):
        """cash_given is the money handed over, in UGX."""
        self.cash_given = cash_given

    def pay(self, amount):
        """Succeed if enough cash was given; return a reference showing the change."""
        if self.cash_given < amount:
            raise PaymentError(
                f"Cash UGX {self.cash_given:,} is less than UGX {amount:,}.")
        return f"CASH-CHANGE-{self.cash_given - amount}"


class MobileMoneyPayment(Payment):
    """SIMULATED mobile money, for learning and testing.

    A REAL version would, inside pay():
      1. send a "request to pay" to the provider (MTN MoMo or Airtel Money,
         directly or through an aggregator such as Pesapal or Flutterwave),
      2. wait for the customer to approve on their phone (a PIN prompt),
      3. receive the provider's confirmation and transaction id,
      4. protect against charging twice if the request is repeated.
    Only THIS class would change; nothing else in the project would.
    """

    PROVIDERS = {"mtn": "mtn_momo", "airtel": "airtel_money"}

    def __init__(self, provider, phone, balance):
        """Choose 'mtn' or 'airtel', then give the wallet's phone number and balance."""
        if provider not in self.PROVIDERS:
            raise InvalidDataError("Provider must be 'mtn' or 'airtel'.")
        self.method_name = self.PROVIDERS[provider]     # e.g. "mtn_momo"
        self.phone = normalise_ug_phone(phone)
        self.balance = balance                          # the provider would tell us this

    def pay(self, amount):
        """Deduct from the simulated wallet and return a pretend transaction id."""
        if self.balance < amount:
            raise PaymentError("Insufficient mobile money balance.")
        self.balance -= amount
        return f"{self.method_name.upper()}-{self.phone[-4:]}"   # pretend transaction id
