"""SQLite access layer: connections, schema creation and indexes."""
import os
import sqlite3
from contextlib import contextmanager

# The database file lives next to this script, so the program finds the same
# data no matter which folder it is launched from.
DEFAULT_DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "inventory_system.db")


class DatabaseManager:
    """Handles SQLite connections and creates the tables the system needs."""

    def __init__(self, db_name: str = DEFAULT_DB):
        self.db_name = db_name
        self._create_tables()

    def get_connection(self) -> sqlite3.Connection:
        """Open a connection with foreign-key checking switched on."""
        conn = sqlite3.connect(self.db_name)
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    @contextmanager
    def transaction(self):
        """Run several statements as ONE all-or-nothing unit of work.

        The connection is committed if the block succeeds, rolled back if it
        raises, and always closed afterwards.
        """
        conn = self.get_connection()
        try:
            yield conn.cursor()
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _create_tables(self):
        """Create the schema if it does not exist yet."""
        with self.transaction() as cursor:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS products (
                    code TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    cost_price REAL NOT NULL,
                    selling_price REAL NOT NULL,
                    stock_qty INTEGER NOT NULL DEFAULT 0,
                    min_stock_level INTEGER DEFAULT 5
                );
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS expenses (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    amount REAL NOT NULL,
                    date TEXT NOT NULL
                );
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS sales (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    product_code TEXT NOT NULL,
                    quantity INTEGER NOT NULL,
                    total_amount REAL NOT NULL,
                    cogs REAL NOT NULL,
                    date TEXT NOT NULL,
                    FOREIGN KEY(product_code) REFERENCES products(code)
                );
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS purchases (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    product_code TEXT NOT NULL,
                    quantity INTEGER NOT NULL,
                    total_cost REAL NOT NULL,
                    date TEXT NOT NULL,
                    FOREIGN KEY(product_code) REFERENCES products(code)
                );
            """)
            # Indexes make date-range reports fast as the history grows.
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_sales_date ON sales(date)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_purchases_date ON purchases(date)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_expenses_date ON expenses(date)")
