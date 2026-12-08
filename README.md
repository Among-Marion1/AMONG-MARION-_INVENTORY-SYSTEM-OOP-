# Inventory, Sales and Profit Management System

An object-oriented Python application that helps a small shop or boutique record
products, sales, purchases and expenses, and see its real profit.
Built for CSC8101 Object-Oriented Programming (UCU) by Among Marion Rebecca.

## Features
- Register, search, edit and delete products (low-stock items shown in red)
- Sales and checkout with automatic stock deduction and a printable receipt
- Purchases / restocking that increase stock automatically
- Expense recording (rent, transport, wages)
- Reports: low stock, sales, purchases, expenses, top sellers, stock value; date filters and CSV export
- Profit summary (revenue, COGS, gross profit, net profit) and a bar chart by day, week or month

## Requirements
- Python 3.9 or newer with Tkinter (included with the standard Python installer)
- No other packages are needed. Data is stored in a local SQLite file.

## Run
```
cd inventory_system
python main.py
```
Optional sample data: `python seed_demo.py` (only fills an empty database).

## Test
```
cd inventory_system
python -m unittest discover -s tests -t . -v
```

## Project structure
| File | Layer | Purpose |
|------|-------|---------|
| `models.py` | Domain | `Product`, `Expense`, abstract `Transaction`, `Sale`, `Purchase`, `Receipt` |
| `exceptions.py` | Domain | Custom, user-friendly error types |
| `database.py` | Data access | `DatabaseManager`, schema, atomic transactions |
| `services.py` | Business logic | `InventoryManager`, `ProfitCalculator`, `ReportGenerator` |
| `gui.py` | Presentation | Tkinter interface with six tabs |
| `tests/` | Testing | 50 unit tests on a temporary database |

## OOP principles
- **Encapsulation:** `Product` keeps its data private and validates every change.
- **Abstraction:** `Transaction` is an abstract base class.
- **Inheritance:** `Sale` and `Purchase` extend `Transaction`.
- **Polymorphism:** `calculate_total()` and `describe()` differ per transaction type.
- **Composition:** each service receives a `DatabaseManager` through its constructor.
