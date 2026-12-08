"""Business logic: inventory operations, profit calculation and reports."""
import csv
import sqlite3

from database import DatabaseManager
from exceptions import (DuplicateProductError, InsufficientStockError,
                        ProductInUseError, ProductNotFoundError, ValidationError)
from models import Product, Sale, Purchase, Expense

PRODUCT_COLUMNS = "code, name, category, cost_price, selling_price, stock_qty, min_stock_level"


def _date_filter(column: str, start: str, end: str):
    """Build an SQL WHERE fragment and parameters for an inclusive date range.

    ``start`` and ``end`` are ``YYYY-MM-DD`` strings; either may be empty.
    """
    clauses, params = [], []
    if start:
        clauses.append(f"date({column}) >= date(?)")
        params.append(start)
    if end:
        clauses.append(f"date({column}) <= date(?)")
        params.append(end)
    return (" WHERE " + " AND ".join(clauses)) if clauses else "", params


class InventoryManager:
    """Registers and edits products and records sales, purchases and expenses."""

    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager

    # ---- products -----------------------------------------------------------
    def register_product(self, product: Product):
        """Save a new product. Raises DuplicateProductError for a repeated code."""
        try:
            with self.db.transaction() as cur:
                cur.execute(
                    f"INSERT INTO products ({PRODUCT_COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (product.code, product.name, product.category, product.cost_price,
                     product.selling_price, product.stock_qty, product.min_stock_level))
        except sqlite3.IntegrityError:
            raise DuplicateProductError(f"Product code '{product.code}' already exists.")

    def get_product(self, code: str):
        """Return the Product with this code, or None if it does not exist."""
        with self.db.transaction() as cur:
            cur.execute(f"SELECT {PRODUCT_COLUMNS} FROM products WHERE code = ?", (str(code).strip(),))
            row = cur.fetchone()
        return Product(*row) if row else None

    def _require_product(self, code: str) -> Product:
        product = self.get_product(code)
        if product is None:
            raise ProductNotFoundError(f"Product '{str(code).strip()}' was not found.")
        return product

    def get_all_products(self):
        """Return every product ordered by name."""
        with self.db.transaction() as cur:
            cur.execute(f"SELECT {PRODUCT_COLUMNS} FROM products ORDER BY name")
            return [Product(*row) for row in cur.fetchall()]

    def search_products(self, term: str):
        """Return products whose code, name or category contains ``term``."""
        like = f"%{str(term).strip()}%"
        with self.db.transaction() as cur:
            cur.execute(
                f"SELECT {PRODUCT_COLUMNS} FROM products "
                "WHERE code LIKE ? OR name LIKE ? OR category LIKE ? ORDER BY name",
                (like, like, like))
            return [Product(*row) for row in cur.fetchall()]

    def update_product(self, code: str, name: str, category: str, cost_price,
                       selling_price, min_stock_level):
        """Edit a product's details. Stock is changed only by sales and purchases."""
        product = self._require_product(code)
        product.name = name
        product.category = category
        product.cost_price = cost_price
        product.selling_price = selling_price
        product.min_stock_level = min_stock_level
        with self.db.transaction() as cur:
            cur.execute(
                "UPDATE products SET name=?, category=?, cost_price=?, selling_price=?, "
                "min_stock_level=? WHERE code=?",
                (product.name, product.category, product.cost_price,
                 product.selling_price, product.min_stock_level, product.code))

    def delete_product(self, code: str):
        """Delete a product that has no sales or purchases yet."""
        self._require_product(code)
        with self.db.transaction() as cur:
            cur.execute("SELECT (SELECT COUNT(*) FROM sales WHERE product_code=?) + "
                        "(SELECT COUNT(*) FROM purchases WHERE product_code=?)", (code, code))
            if cur.fetchone()[0] > 0:
                raise ProductInUseError(
                    "This product already has sales or purchases, so it cannot be deleted.")
            cur.execute("DELETE FROM products WHERE code=?", (code,))

    # ---- transactions -------------------------------------------------------
    def record_sale(self, sale: Sale):
        """Record a sale and reduce stock in ONE atomic step.

        The ``stock_qty >= ?`` condition inside the UPDATE means two sales can
        never push stock below zero, even if they happen at the same moment.
        """
        product = self._require_product(sale.product_code)
        with self.db.transaction() as cur:
            cur.execute(
                "UPDATE products SET stock_qty = stock_qty - ? WHERE code = ? AND stock_qty >= ?",
                (sale.quantity, sale.product_code, sale.quantity))
            if cur.rowcount == 0:
                cur.execute("SELECT stock_qty FROM products WHERE code = ?", (sale.product_code,))
                available = cur.fetchone()[0]
                raise InsufficientStockError(f"Insufficient stock! Only {available} available.")
            cur.execute(
                "INSERT INTO sales (product_code, quantity, total_amount, cogs, date) VALUES (?, ?, ?, ?, ?)",
                (sale.product_code, sale.quantity, sale.calculate_total(), sale.calculate_cogs(), sale.date))
            sale.trans_id = cur.lastrowid
        return product

    def record_purchase(self, purchase: Purchase):
        """Record a stock purchase and increase stock in ONE atomic step."""
        self._require_product(purchase.product_code)
        with self.db.transaction() as cur:
            cur.execute("UPDATE products SET stock_qty = stock_qty + ? WHERE code = ?",
                        (purchase.quantity, purchase.product_code))
            cur.execute(
                "INSERT INTO purchases (product_code, quantity, total_cost, date) VALUES (?, ?, ?, ?)",
                (purchase.product_code, purchase.quantity, purchase.calculate_total(), purchase.date))
            purchase.trans_id = cur.lastrowid

    def record_expense(self, expense: Expense):
        """Save an operating expense."""
        with self.db.transaction() as cur:
            cur.execute("INSERT INTO expenses (title, amount, date) VALUES (?, ?, ?)",
                        (expense.title, expense.amount, expense.date))
            expense.id = cur.lastrowid


class ProfitCalculator:
    """Works out revenue, cost of goods sold, gross profit and net profit."""

    PERIOD_FORMATS = {"Daily": "%Y-%m-%d", "Weekly": "%Y-W%W", "Monthly": "%Y-%m"}

    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager

    def get_financial_summary(self, start: str = "", end: str = ""):
        """Return totals for all time, or for an inclusive ``YYYY-MM-DD`` range."""
        where, params = _date_filter("date", start, end)
        with self.db.transaction() as cur:
            cur.execute(f"SELECT COALESCE(SUM(total_amount),0), COALESCE(SUM(cogs),0) FROM sales{where}", params)
            revenue, cogs = cur.fetchone()
            cur.execute(f"SELECT COALESCE(SUM(amount),0) FROM expenses{where}", params)
            expenses = cur.fetchone()[0]
        gross = revenue - cogs
        return {"revenue": revenue, "cogs": cogs, "gross_profit": gross,
                "expenses": expenses, "net_profit": gross - expenses}

    def get_profit_by_period(self, granularity: str = "Monthly", start: str = "", end: str = ""):
        """Return ``[(period, revenue, cogs, expenses, net_profit), ...]`` oldest first."""
        if granularity not in self.PERIOD_FORMATS:
            raise ValidationError("Period must be Daily, Weekly or Monthly.")
        fmt = self.PERIOD_FORMATS[granularity]
        where, params = _date_filter("date", start, end)
        data = {}
        with self.db.transaction() as cur:
            cur.execute(f"SELECT strftime('{fmt}', date), SUM(total_amount), SUM(cogs) FROM sales{where} GROUP BY 1", params)
            for period, rev, cogs in cur.fetchall():
                data[period] = [rev, cogs, 0.0]
            cur.execute(f"SELECT strftime('{fmt}', date), SUM(amount) FROM expenses{where} GROUP BY 1", params)
            for period, amount in cur.fetchall():
                data.setdefault(period, [0.0, 0.0, 0.0])[2] = amount
        return [(p, r, c, e, r - c - e) for p, (r, c, e) in sorted(data.items())]


class ReportGenerator:
    """Builds the tables shown on the Reports tab and exports them to CSV."""

    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager

    def get_low_stock_report(self):
        """Products at or below their minimum stock level."""
        with self.db.transaction() as cur:
            cur.execute("SELECT code, name, stock_qty, min_stock_level FROM products "
                        "WHERE stock_qty <= min_stock_level ORDER BY stock_qty")
            return cur.fetchall()

    def get_sales_history(self, start: str = "", end: str = ""):
        """Sales newest first: (id, product name, quantity, total, date)."""
        where, params = _date_filter("s.date", start, end)
        with self.db.transaction() as cur:
            cur.execute("SELECT s.id, p.name, s.quantity, s.total_amount, s.date "
                        f"FROM sales s JOIN products p ON s.product_code = p.code{where} ORDER BY s.id DESC", params)
            return cur.fetchall()

    def get_purchase_history(self, start: str = "", end: str = ""):
        """Purchases newest first: (id, product name, quantity, total cost, date)."""
        where, params = _date_filter("pu.date", start, end)
        with self.db.transaction() as cur:
            cur.execute("SELECT pu.id, p.name, pu.quantity, pu.total_cost, pu.date "
                        f"FROM purchases pu JOIN products p ON pu.product_code = p.code{where} ORDER BY pu.id DESC", params)
            return cur.fetchall()

    def get_expense_history(self, start: str = "", end: str = ""):
        """Expenses newest first: (id, title, amount, date)."""
        where, params = _date_filter("date", start, end)
        with self.db.transaction() as cur:
            cur.execute(f"SELECT id, title, amount, date FROM expenses{where} ORDER BY id DESC", params)
            return cur.fetchall()

    def get_top_products(self, limit: int = 5, start: str = "", end: str = ""):
        """Best sellers by revenue: (name, units sold, revenue, profit)."""
        where, params = _date_filter("s.date", start, end)
        with self.db.transaction() as cur:
            cur.execute("SELECT p.name, SUM(s.quantity), SUM(s.total_amount), SUM(s.total_amount - s.cogs) "
                        f"FROM sales s JOIN products p ON s.product_code = p.code{where} "
                        "GROUP BY p.code ORDER BY SUM(s.total_amount) DESC LIMIT ?", params + [int(limit)])
            return cur.fetchall()

    def get_inventory_value(self):
        """Value of stock on hand: (units, value at cost, value at selling price)."""
        with self.db.transaction() as cur:
            cur.execute("SELECT COALESCE(SUM(stock_qty),0), COALESCE(SUM(stock_qty*cost_price),0), "
                        "COALESCE(SUM(stock_qty*selling_price),0) FROM products")
            return cur.fetchone()

    @staticmethod
    def export_csv(path: str, headers, rows):
        """Write ``rows`` to a CSV file at ``path`` with a header line."""
        with open(path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(headers)
            writer.writerows(rows)
