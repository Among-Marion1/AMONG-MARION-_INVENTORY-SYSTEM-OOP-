"""Unit tests for the domain model (models.py)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from exceptions import ValidationError, InsufficientStockError  # noqa: E402
from models import Product, Expense, Transaction, Sale, Purchase, Receipt  # noqa: E402


def make_product(**overrides):
    values = dict(code="P001", name="Ladies dress", category="Dresses",
                  cost_price=30000, selling_price=45000, stock_qty=10, min_stock_level=3)
    values.update(overrides)
    return Product(**values)


class ProductTests(unittest.TestCase):
    def test_valid_product_is_created(self):
        p = make_product()
        self.assertEqual((p.code, p.stock_qty), ("P001", 10))

    def test_negative_cost_price_rejected(self):
        with self.assertRaises(ValidationError):
            make_product(cost_price=-5)

    def test_negative_selling_price_rejected(self):
        with self.assertRaises(ValidationError):
            make_product(selling_price=-1)

    def test_negative_opening_stock_rejected(self):
        with self.assertRaises(ValidationError):
            make_product(stock_qty=-3)

    def test_empty_name_rejected(self):
        with self.assertRaises(ValidationError):
            make_product(name="   ")

    def test_text_in_number_field_gives_friendly_error(self):
        with self.assertRaises(ValidationError) as ctx:
            make_product(cost_price="abc")
        self.assertIn("must be a number", str(ctx.exception))

    def test_stock_cannot_be_assigned_directly(self):
        p = make_product()
        with self.assertRaises(AttributeError):
            p.stock_qty = 99

    def test_code_cannot_be_changed(self):
        p = make_product()
        with self.assertRaises(AttributeError):
            p.code = "X"

    def test_update_stock_adds_and_removes(self):
        p = make_product()
        p.update_stock(5)
        p.update_stock(-12)
        self.assertEqual(p.stock_qty, 3)

    def test_update_stock_below_zero_rejected(self):
        p = make_product(stock_qty=2)
        with self.assertRaises(InsufficientStockError):
            p.update_stock(-3)
        self.assertEqual(p.stock_qty, 2)

    def test_low_stock_flag(self):
        self.assertTrue(make_product(stock_qty=3, min_stock_level=3).is_low_stock())
        self.assertFalse(make_product(stock_qty=4, min_stock_level=3).is_low_stock())

    def test_margin_calculation(self):
        p = make_product(cost_price=30000, selling_price=40000)
        self.assertEqual(p.unit_profit(), 10000)
        self.assertEqual(p.margin_percent(), 25.0)


class TransactionTests(unittest.TestCase):
    def test_abstract_class_cannot_be_instantiated(self):
        with self.assertRaises(TypeError):
            Transaction("P001", 1)

    def test_zero_quantity_rejected(self):
        with self.assertRaises(ValidationError):
            Sale("P001", 0, 10, 5)

    def test_sale_totals(self):
        s = Sale("P001", 5, 4000, 3000)
        self.assertEqual((s.calculate_total(), s.calculate_cogs(), s.calculate_profit()), (20000, 15000, 5000))

    def test_purchase_total(self):
        self.assertEqual(Purchase("P001", 20, 1500).calculate_total(), 30000)

    def test_polymorphism(self):
        items = [Sale("P001", 2, 4000, 3000), Purchase("P001", 2, 3000)]
        self.assertEqual([t.calculate_total() for t in items], [8000, 6000])
        self.assertTrue(items[0].describe().startswith("Sale"))
        self.assertTrue(items[1].describe().startswith("Purchase"))

    def test_text_quantity_rejected(self):
        with self.assertRaises(ValidationError):
            Sale("P001", "two", 10, 5)


class ExpenseAndReceiptTests(unittest.TestCase):
    def test_negative_expense_rejected(self):
        with self.assertRaises(ValidationError):
            Expense("Rent", -1)

    def test_empty_title_rejected(self):
        with self.assertRaises(ValidationError):
            Expense("", 100)

    def test_receipt_contains_total_and_item(self):
        sale = Sale("P001", 2, 45000, 30000, date="2026-12-06 10:00:00")
        text = Receipt(sale, "Ladies dress", "Test Boutique").render()
        for expected in ("Test Boutique", "Ladies dress", "UGX 90,000", "2026-12-06"):
            self.assertIn(expected, text)


if __name__ == "__main__":
    unittest.main()
