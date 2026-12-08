"""Fill a database with sample boutique data so the reports and chart have something to show.

Usage (from the inventory_system folder)::

    python seed_demo.py                 # adds demo data to the main database (only if it is empty)
    python seed_demo.py demo.db         # or write it to a separate file
"""
import sys

from database import DatabaseManager
from models import Expense, Product, Purchase, Sale
from services import InventoryManager

PRODUCTS = [  # code, name, category, cost, selling, opening stock, minimum
    ("D001", "Ladies maxi dress", "Dresses", 30000, 45000, 6, 4),
    ("B001", "Kitenge blouse", "Tops", 15000, 25000, 8, 4),
    ("J001", "Denim jeans", "Trousers", 28000, 40000, 5, 3),
    ("S001", "Silk scarf", "Accessories", 6000, 12000, 10, 5),
    ("H001", "Leather handbag", "Bags", 40000, 65000, 3, 2),
    ("F001", "Heeled sandals", "Shoes", 25000, 38000, 4, 3),
]
# (month, product code, quantity) - sales spread through the months
SALES = [
    ("2026-08", "D001", 3), ("2026-08", "B001", 4), ("2026-08", "S001", 5),
    ("2026-09", "D001", 4), ("2026-09", "J001", 2), ("2026-09", "H001", 1), ("2026-09", "S001", 4),
    ("2026-10", "B001", 6), ("2026-10", "D001", 5), ("2026-10", "F001", 3), ("2026-10", "J001", 3),
    ("2026-11", "D001", 6), ("2026-11", "H001", 2), ("2026-11", "B001", 5), ("2026-11", "S001", 6),
    ("2026-12", "D001", 4), ("2026-12", "F001", 2), ("2026-12", "J001", 3), ("2026-12", "B001", 4),
]
RESTOCKS = [("2026-08", "D001", 10), ("2026-09", "B001", 12), ("2026-10", "S001", 15),
            ("2026-10", "J001", 8), ("2026-11", "D001", 12), ("2026-11", "F001", 6)]
EXPENSES = [("Shop rent", 60000), ("Transport to supplier", 30000), ("Electricity and airtime", 20000)]


def seed(db_path=None):
    db = DatabaseManager(db_path) if db_path else DatabaseManager()
    inv = InventoryManager(db)
    if inv.get_all_products():
        print("Database already has products - nothing added.")
        return
    for code, name, cat, cost, price, stock, minimum in PRODUCTS:
        inv.register_product(Product(code, name, cat, cost, price, stock, minimum))
    prices = {p[0]: (p[3], p[4]) for p in PRODUCTS}
    for month, code, qty in RESTOCKS:
        inv.record_purchase(Purchase(code, qty, prices[code][0], date=f"{month}-03 09:00:00"))
    for month, code, qty in SALES:
        cost, price = prices[code]
        inv.record_sale(Sale(code, qty, price, cost, date=f"{month}-15 14:00:00"))
    for month in sorted({m for m, _, _ in SALES}):
        for title, amount in EXPENSES:
            inv.record_expense(Expense(title, amount, date=f"{month}-05 08:00:00"))
    print("Demo data added.")


if __name__ == "__main__":
    seed(sys.argv[1] if len(sys.argv) > 1 else None)
