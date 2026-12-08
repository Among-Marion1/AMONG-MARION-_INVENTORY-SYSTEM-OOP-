"""Domain model: products, expenses, transactions and receipts.

This module demonstrates the four core OOP principles:

* Encapsulation  - ``Product`` hides its data behind validated properties.
* Abstraction    - ``Transaction`` is an abstract base class.
* Inheritance    - ``Sale`` and ``Purchase`` inherit from ``Transaction``.
* Polymorphism   - ``calculate_total()`` and ``describe()`` behave differently
                   in each subclass but are called the same way.
"""
from abc import ABC, abstractmethod
from datetime import datetime

from exceptions import ValidationError, InsufficientStockError

DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def _now() -> str:
    """Return the current date and time as text, e.g. ``2026-12-06 16:40:00``."""
    return datetime.now().strftime(DATE_FORMAT)


def _clean_text(value, label: str) -> str:
    """Return ``value`` stripped of spaces, or raise if it is empty."""
    text = str(value).strip() if value is not None else ""
    if not text:
        raise ValidationError(f"{label} cannot be empty.")
    return text


def _to_number(value, label: str, kind=float):
    """Convert ``value`` to a number (``float`` or ``int``) or raise a friendly error."""
    try:
        return kind(value)
    except (TypeError, ValueError):
        wanted = "a whole number" if kind is int else "a number"
        raise ValidationError(f"{label} must be {wanted}.")


class Product:
    """An item for sale in the shop (Encapsulation).

    Code, name and category are validated text. Prices must not be negative.
    Stock can only change through :meth:`update_stock`, never by direct assignment.
    """

    def __init__(self, code: str, name: str, category: str, cost_price: float,
                 selling_price: float, stock_qty: int, min_stock_level: int = 5):
        self.__code = _clean_text(code, "Product code")
        self.name = name
        self.category = category
        self.cost_price = cost_price
        self.selling_price = selling_price
        stock = _to_number(stock_qty, "Stock quantity", int)
        if stock < 0:
            raise ValidationError("Stock quantity cannot be negative.")
        self.__stock_qty = stock
        self.min_stock_level = min_stock_level

    # ---- read-only identity -------------------------------------------------
    @property
    def code(self) -> str:
        return self.__code

    # ---- validated, editable details ---------------------------------------
    @property
    def name(self) -> str:
        return self.__name

    @name.setter
    def name(self, value: str):
        self.__name = _clean_text(value, "Product name")

    @property
    def category(self) -> str:
        return self.__category

    @category.setter
    def category(self, value: str):
        self.__category = _clean_text(value, "Category")

    @property
    def cost_price(self) -> float:
        return self.__cost_price

    @cost_price.setter
    def cost_price(self, value: float):
        value = _to_number(value, "Cost price")
        if value < 0:
            raise ValidationError("Cost price cannot be negative.")
        self.__cost_price = value

    @property
    def selling_price(self) -> float:
        return self.__selling_price

    @selling_price.setter
    def selling_price(self, value: float):
        value = _to_number(value, "Selling price")
        if value < 0:
            raise ValidationError("Selling price cannot be negative.")
        self.__selling_price = value

    @property
    def min_stock_level(self) -> int:
        return self.__min_stock_level

    @min_stock_level.setter
    def min_stock_level(self, value: int):
        value = _to_number(value, "Minimum stock level", int)
        if value < 0:
            raise ValidationError("Minimum stock level cannot be negative.")
        self.__min_stock_level = value

    # ---- stock is read-only; change it with update_stock() ------------------
    @property
    def stock_qty(self) -> int:
        return self.__stock_qty

    def update_stock(self, amount: int):
        """Add (positive) or remove (negative) units, never going below zero."""
        if self.__stock_qty + amount < 0:
            raise InsufficientStockError(
                f"Insufficient stock! Only {self.__stock_qty} available.")
        self.__stock_qty += amount

    # ---- behaviour ----------------------------------------------------------
    def is_low_stock(self) -> bool:
        """True when stock has fallen to or below the minimum level."""
        return self.__stock_qty <= self.__min_stock_level

    def unit_profit(self) -> float:
        """Profit made on one unit at the current prices."""
        return self.__selling_price - self.__cost_price

    def margin_percent(self) -> float:
        """Profit as a percentage of the selling price (0 if the price is 0)."""
        if self.__selling_price == 0:
            return 0.0
        return round(self.unit_profit() / self.__selling_price * 100, 1)

    def __repr__(self):
        return f"Product({self.__code!r}, {self.__name!r}, stock={self.__stock_qty})"


class Expense:
    """A business operating expense such as rent, transport or wages."""

    def __init__(self, title: str, amount: float, date: str = None, expense_id: int = None):
        self.id = expense_id
        self.title = _clean_text(title, "Expense title")
        amount = _to_number(amount, "Expense amount")
        if amount <= 0:
            raise ValidationError("Expense amount must be positive.")
        self.amount = amount
        self.date = date or _now()


class Transaction(ABC):
    """Abstract base class for stock movements (Abstraction).

    It holds the fields and checks shared by every transaction; subclasses must
    implement :meth:`calculate_total` and :meth:`describe`.
    """

    def __init__(self, product_code: str, quantity: int, date: str = None, trans_id: int = None):
        self.trans_id = trans_id
        self.product_code = _clean_text(product_code, "Product code")
        quantity = _to_number(quantity, "Quantity", int)
        if quantity <= 0:
            raise ValidationError("Quantity must be greater than zero.")
        self.quantity = quantity
        self.date = date or _now()

    @abstractmethod
    def calculate_total(self) -> float:
        """Money value of the transaction (implemented by each subclass)."""

    @abstractmethod
    def describe(self) -> str:
        """One-line human-readable description (implemented by each subclass)."""


class Sale(Transaction):
    """A customer sale (Inheritance and Polymorphism)."""

    def __init__(self, product_code: str, quantity: int, unit_selling_price: float,
                 unit_cost_price: float, date: str = None, trans_id: int = None):
        super().__init__(product_code, quantity, date, trans_id)
        self.unit_selling_price = _to_number(unit_selling_price, "Selling price")
        self.unit_cost_price = _to_number(unit_cost_price, "Cost price")

    def calculate_total(self) -> float:
        """Revenue earned from this sale."""
        return self.quantity * self.unit_selling_price

    def calculate_cogs(self) -> float:
        """Cost of goods sold for this sale."""
        return self.quantity * self.unit_cost_price

    def calculate_profit(self) -> float:
        """Gross profit on this sale."""
        return self.calculate_total() - self.calculate_cogs()

    def describe(self) -> str:
        return f"Sale of {self.quantity} x {self.product_code} for UGX {self.calculate_total():,.0f}"


class Purchase(Transaction):
    """A stock purchase from a supplier (Inheritance and Polymorphism)."""

    def __init__(self, product_code: str, quantity: int, unit_cost_price: float,
                 date: str = None, trans_id: int = None):
        super().__init__(product_code, quantity, date, trans_id)
        unit_cost_price = _to_number(unit_cost_price, "Cost price")
        if unit_cost_price < 0:
            raise ValidationError("Cost price cannot be negative.")
        self.unit_cost_price = unit_cost_price

    def calculate_total(self) -> float:
        """Money spent on this purchase."""
        return self.quantity * self.unit_cost_price

    def describe(self) -> str:
        return f"Purchase of {self.quantity} x {self.product_code} for UGX {self.calculate_total():,.0f}"


class Receipt:
    """Builds a printable text receipt for a completed sale."""

    WIDTH = 40

    def __init__(self, sale: Sale, product_name: str, shop_name: str = "My Boutique"):
        self.sale = sale
        self.product_name = product_name
        self.shop_name = shop_name

    def render(self) -> str:
        """Return the receipt as multi-line text."""
        line = "-" * self.WIDTH
        s = self.sale
        rows = [
            self.shop_name.center(self.WIDTH),
            "SALES RECEIPT".center(self.WIDTH),
            line,
            f"Date : {s.date}",
            f"Item : {self.product_name} ({s.product_code})",
            f"Qty  : {s.quantity}",
            f"Price: UGX {s.unit_selling_price:,.0f}",
            line,
            f"TOTAL: UGX {s.calculate_total():,.0f}",
            line,
            "Thank you for shopping with us!".center(self.WIDTH),
        ]
        return "\n".join(rows)
