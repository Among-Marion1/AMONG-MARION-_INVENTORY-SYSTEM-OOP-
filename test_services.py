"""Unit tests for the service layer (services.py) using a temporary database."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database import DatabaseManager  # noqa: E402
from exceptions import (DuplicateProductError, InsufficientStockError,  # noqa: E402
                        ProductInUseError, ProductNotFoundError, ValidationError)
from models import Product, Sale, Purchase, Expense  # noqa: E402
from services import InventoryManager, ProfitCalculator, ReportGenerator  # noqa: E402


class ServiceTestCase(unittest.TestCase):
    """Creates a fresh database file for every test."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = DatabaseManager(os.path.join(self.tmp.name, "test.db"))
        self.inv = InventoryManager(self.db)
        self.profit = ProfitCalculator(self.db)
        self.reports = ReportGenerator(self.db)
        self.inv.register_product(Product("P001", "Ladies dress", "Dresses", 3000, 4000, 50, 10))
        self.inv.register_product(Product("P002", "Scarf", "Accessories", 1500, 2500, 12, 10))

    def tearDown(self):
        self.tmp.cleanup()


class ProductServiceTests(ServiceTestCase):
    def test_register_and_fetch(self):
        p = self.inv.get_product("P001")
        self.assertEqual((p.name, p.stock_qty), ("Ladies dress", 50))

    def test_duplicate_code_gives_friendly_error(self):
        with self.assertRaises(DuplicateProductError) as ctx:
            self.inv.register_product(Product("P001", "X", "Y", 1, 2, 3))
        self.assertIn("already exists", str(ctx.exception))

    def test_unknown_product_returns_none(self):
        self.assertIsNone(self.inv.get_product("ZZZ"))

    def test_search_by_name_and_category(self):
        self.assertEqual([p.code for p in self.inv.search_products("dress")], ["P001"])
        self.assertEqual([p.code for p in self.inv.search_products("access")], ["P002"])
        self.assertEqual(self.inv.search_products("nothing-here"), [])

    def test_update_product(self):
        self.inv.update_product("P001", "Maxi dress", "Dresses", 3500, 5000, 8)
        p = self.inv.get_product("P001")
        self.assertEqual((p.name, p.cost_price, p.selling_price, p.min_stock_level, p.stock_qty),
                         ("Maxi dress", 3500, 5000, 8, 50))

    def test_update_with_invalid_value_leaves_data_unchanged(self):
        with self.assertRaises(ValidationError):
            self.inv.update_product("P001", "Maxi dress", "Dresses", -1, 5000, 8)
        self.assertEqual(self.inv.get_product("P001").name, "Ladies dress")

    def test_update_unknown_product(self):
        with self.assertRaises(ProductNotFoundError):
            self.inv.update_product("ZZZ", "a", "b", 1, 2, 3)

    def test_delete_unused_product(self):
        self.inv.delete_product("P002")
        self.assertIsNone(self.inv.get_product("P002"))

    def test_cannot_delete_product_with_sales(self):
        self.inv.record_sale(Sale("P001", 1, 4000, 3000))
        with self.assertRaises(ProductInUseError):
            self.inv.delete_product("P001")
        self.assertIsNotNone(self.inv.get_product("P001"))


class TransactionServiceTests(ServiceTestCase):
    def test_sale_reduces_stock(self):
        self.inv.record_sale(Sale("P001", 5, 4000, 3000))
        self.assertEqual(self.inv.get_product("P001").stock_qty, 45)

    def test_oversell_rejected_and_nothing_changes(self):
        with self.assertRaises(InsufficientStockError) as ctx:
            self.inv.record_sale(Sale("P001", 500, 4000, 3000))
        self.assertIn("Only 50 available", str(ctx.exception))
        self.assertEqual(self.inv.get_product("P001").stock_qty, 50)
        self.assertEqual(self.reports.get_sales_history(), [])

    def test_selling_exact_stock_is_allowed(self):
        self.inv.record_sale(Sale("P002", 12, 2500, 1500))
        self.assertEqual(self.inv.get_product("P002").stock_qty, 0)

    def test_sale_of_unknown_product(self):
        with self.assertRaises(ProductNotFoundError):
            self.inv.record_sale(Sale("ZZZ", 1, 1, 1))

    def test_purchase_increases_stock(self):
        self.inv.record_purchase(Purchase("P002", 20, 1500))
        self.assertEqual(self.inv.get_product("P002").stock_qty, 32)

    def test_purchase_of_unknown_product(self):
        with self.assertRaises(ProductNotFoundError):
            self.inv.record_purchase(Purchase("ZZZ", 1, 1))

    def test_sale_gets_database_id(self):
        sale = Sale("P001", 1, 4000, 3000)
        self.inv.record_sale(sale)
        self.assertEqual(sale.trans_id, 1)


class ProfitTests(ServiceTestCase):
    def setUp(self):
        super().setUp()
        self.inv.record_sale(Sale("P001", 5, 4000, 3000, date="2026-11-10 10:00:00"))
        self.inv.record_sale(Sale("P002", 2, 2500, 1500, date="2026-12-02 11:00:00"))
        self.inv.record_expense(Expense("Rent", 3000, date="2026-12-01 08:00:00"))

    def test_all_time_summary(self):
        s = self.profit.get_financial_summary()
        self.assertEqual((s["revenue"], s["cogs"], s["gross_profit"], s["expenses"], s["net_profit"]),
                         (25000, 18000, 7000, 3000, 4000))

    def test_date_range_summary(self):
        s = self.profit.get_financial_summary("2026-12-01", "2026-12-31")
        self.assertEqual((s["revenue"], s["gross_profit"], s["net_profit"]), (5000, 2000, -1000))

    def test_loss_is_reported_as_negative(self):
        self.assertLess(self.profit.get_financial_summary("2026-12-01", "2026-12-31")["net_profit"], 0)

    def test_empty_database_summary_is_zero(self):
        empty = ProfitCalculator(DatabaseManager(os.path.join(self.tmp.name, "empty.db")))
        self.assertEqual(empty.get_financial_summary()["net_profit"], 0)

    def test_profit_by_month(self):
        rows = self.profit.get_profit_by_period("Monthly")
        self.assertEqual([r[0] for r in rows], ["2026-11", "2026-12"])
        self.assertEqual([r[4] for r in rows], [5000, -1000])

    def test_invalid_period_rejected(self):
        with self.assertRaises(ValidationError):
            self.profit.get_profit_by_period("Yearly")


class ReportTests(ServiceTestCase):
    def test_low_stock_report(self):
        self.inv.record_sale(Sale("P002", 3, 2500, 1500))  # stock 12 -> 9, minimum is 10
        self.assertEqual([r[0] for r in self.reports.get_low_stock_report()], ["P002"])

    def test_low_stock_clears_after_restock(self):
        self.inv.record_sale(Sale("P002", 3, 2500, 1500))
        self.assertEqual(len(self.reports.get_low_stock_report()), 1)
        self.inv.record_purchase(Purchase("P002", 20, 1500))
        self.assertEqual(self.reports.get_low_stock_report(), [])

    def test_sales_history_and_filter(self):
        self.inv.record_sale(Sale("P001", 1, 4000, 3000, date="2026-11-10 10:00:00"))
        self.inv.record_sale(Sale("P001", 2, 4000, 3000, date="2026-12-05 10:00:00"))
        self.assertEqual(len(self.reports.get_sales_history()), 2)
        self.assertEqual(len(self.reports.get_sales_history("2026-12-01", "2026-12-31")), 1)

    def test_purchase_and_expense_history(self):
        self.inv.record_purchase(Purchase("P002", 5, 1500))
        self.inv.record_expense(Expense("Transport", 2000))
        self.assertEqual(len(self.reports.get_purchase_history()), 1)
        self.assertEqual(self.reports.get_expense_history()[0][1], "Transport")

    def test_top_products_ranked_by_revenue(self):
        self.inv.record_sale(Sale("P001", 1, 4000, 3000))
        self.inv.record_sale(Sale("P002", 3, 2500, 1500))
        top = self.reports.get_top_products(5)
        self.assertEqual([t[0] for t in top], ["Scarf", "Ladies dress"])
        self.assertEqual(top[0][1:], (3, 7500, 3000))

    def test_inventory_value(self):
        units, at_cost, at_price = self.reports.get_inventory_value()
        self.assertEqual((units, at_cost, at_price), (62, 50 * 3000 + 12 * 1500, 50 * 4000 + 12 * 2500))

    def test_csv_export(self):
        path = os.path.join(self.tmp.name, "out.csv")
        ReportGenerator.export_csv(path, ["Code", "Name"], [("P001", "Dress")])
        with open(path, encoding="utf-8") as handle:
            self.assertEqual(handle.read().splitlines(), ["Code,Name", "P001,Dress"])


if __name__ == "__main__":
    unittest.main()
