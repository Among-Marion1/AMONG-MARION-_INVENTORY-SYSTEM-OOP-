"""Tkinter user interface for the Inventory, Sales and Profit Management System."""
import functools
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox, ttk

from database import DatabaseManager
from exceptions import InventoryError
from models import Expense, Product, Purchase, Receipt, Sale
from services import InventoryManager, ProfitCalculator, ReportGenerator

SHOP_NAME = "My Boutique"
GREEN, RED, GREY = "#2e7d32", "#c62828", "#555555"


def money(value) -> str:
    """Format a number as Uganda shillings, e.g. ``UGX 45,000``."""
    return f"UGX {value:,.0f}"


def today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def handle_errors(method):
    """Run a button action and show friendly dialogs instead of crashing.

    Business-rule problems (``InventoryError``) appear as warnings; anything
    unexpected appears as an error message so the program keeps running.
    """
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        try:
            return method(self, *args, **kwargs)
        except InventoryError as err:
            messagebox.showwarning("Please check your input", str(err))
        except Exception as err:  # last-resort safety net for the user interface
            messagebox.showerror("Unexpected error", f"Something went wrong:\n{err}")
    return wrapper


class ApplicationGUI(tk.Tk):
    """Main window with six tabs: inventory, sales, purchases, expenses, reports, profit."""

    def __init__(self, db_path=None):
        super().__init__()
        self.title("Inventory, Sales & Profit Management System - Among Marion Rebecca")
        self.geometry("1100x700")
        self.minsize(900, 600)

        self.db_manager = DatabaseManager(db_path) if db_path else DatabaseManager()
        self.inv_manager = InventoryManager(self.db_manager)
        self.profit_calc = ProfitCalculator(self.db_manager)
        self.report_gen = ReportGenerator(self.db_manager)
        self._chart_rows = []

        self._build_ui()
        self._refresh_all()

    # ------------------------------------------------------------------ layout
    def _build_ui(self):
        self.status_var = tk.StringVar()
        self.status_lbl = ttk.Label(self, textvariable=self.status_var, anchor="w", padding=(8, 4))
        self.status_lbl.pack(side="bottom", fill="x")

        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True)
        tabs = [("inventory_tab", "Inventory & Stock"), ("sales_tab", "Sales & Checkout"),
                ("purchases_tab", "Purchases / Restock"), ("expenses_tab", "Expenses"),
                ("reports_tab", "Reports"), ("financials_tab", "Profit & Charts")]
        for attr, text in tabs:
            frame = ttk.Frame(self.notebook)
            setattr(self, attr, frame)
            self.notebook.add(frame, text=text)

        self._setup_inventory_tab()
        self._setup_sales_tab()
        self._setup_purchases_tab()
        self._setup_expenses_tab()
        self._setup_reports_tab()
        self._setup_financials_tab()

    @staticmethod
    def _make_tree(parent, columns, widths=None, height=None):
        """Create a Treeview with a vertical scrollbar and return the Treeview."""
        holder = ttk.Frame(parent)
        holder.pack(fill="both", expand=True)
        options = {"columns": columns, "show": "headings"}
        if height:
            options["height"] = height
        tree = ttk.Treeview(holder, **options)
        scroll = ttk.Scrollbar(holder, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        for i, col in enumerate(columns):
            tree.heading(col, text=col)
            tree.column(col, width=(widths[i] if widths else 90), anchor="w")
        tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        return tree

    @staticmethod
    def _fill_tree(tree, rows, tags=None, iids=None):
        """Replace the rows of a Treeview. ``iids`` keeps exact text such as codes with leading zeros."""
        for item in tree.get_children():
            tree.delete(item)
        for i, row in enumerate(rows):
            extra = {"iid": iids[i]} if iids else {}
            tree.insert("", "end", values=row, tags=(tags[i],) if tags and tags[i] else (), **extra)

    def _product_choices(self):
        return [f"{p.code} - {p.name}" for p in self.inv_manager.get_all_products()]

    @staticmethod
    def _code_of(choice: str) -> str:
        """Extract the product code from a combobox entry like ``P001 - Dress``."""
        return choice.split(" - ")[0].strip()

    # --------------------------------------------------------- INVENTORY TAB
    def _setup_inventory_tab(self):
        left = ttk.LabelFrame(self.inventory_tab, text="Add / Edit Product")
        left.pack(side="left", fill="y", padx=10, pady=10)

        self.fields = ["Code", "Name", "Category", "Cost Price", "Selling Price",
                       "Opening Stock", "Min Stock Level"]
        self.entries = {}
        for name in self.fields:
            ttk.Label(left, text=name).pack(anchor="w", padx=5, pady=(4, 0))
            entry = ttk.Entry(left, width=26)
            entry.pack(fill="x", padx=5, pady=2)
            self.entries[name] = entry
        self.entries["Min Stock Level"].insert(0, "5")

        ttk.Button(left, text="Register New Product", command=self._add_product).pack(fill="x", padx=5, pady=(12, 3))
        ttk.Button(left, text="Update Selected Product", command=self._update_product).pack(fill="x", padx=5, pady=3)
        ttk.Button(left, text="Delete Selected Product", command=self._delete_product).pack(fill="x", padx=5, pady=3)
        ttk.Button(left, text="Clear Form", command=self._clear_form).pack(fill="x", padx=5, pady=3)
        ttk.Label(left, text="Tip: click a product in the table to edit it.\nStock changes through sales and purchases.",
                  foreground=GREY, justify="left").pack(anchor="w", padx=5, pady=8)

        right = ttk.LabelFrame(self.inventory_tab, text="Current Products (red = low stock)")
        right.pack(side="right", fill="both", expand=True, padx=10, pady=10)
        bar = ttk.Frame(right)
        bar.pack(fill="x", padx=5, pady=5)
        ttk.Label(bar, text="Search:").pack(side="left")
        self.search_var = tk.StringVar()
        search = ttk.Entry(bar, textvariable=self.search_var, width=30)
        search.pack(side="left", padx=5)
        search.bind("<KeyRelease>", lambda _e: self._refresh_inventory_table())
        ttk.Button(bar, text="Clear", command=lambda: (self.search_var.set(""), self._refresh_inventory_table())).pack(side="left")

        cols = ("Code", "Name", "Category", "Cost", "Selling", "Margin %", "Stock", "Min")
        self.tree_inventory = self._make_tree(right, cols, (70, 160, 110, 90, 90, 70, 60, 50))
        self.tree_inventory.tag_configure("low", foreground=RED)
        self.tree_inventory.bind("<<TreeviewSelect>>", self._on_product_selected)

    def _form_values(self):
        return {name: entry.get() for name, entry in self.entries.items()}

    @handle_errors
    def _add_product(self):
        v = self._form_values()
        product = Product(v["Code"], v["Name"], v["Category"], v["Cost Price"], v["Selling Price"],
                          v["Opening Stock"] or 0, v["Min Stock Level"] or 5)
        self.inv_manager.register_product(product)
        messagebox.showinfo("Success", f"{product.name} registered successfully!")
        self._clear_form()
        self._refresh_all()

    @handle_errors
    def _update_product(self):
        v = self._form_values()
        self.inv_manager.update_product(v["Code"], v["Name"], v["Category"], v["Cost Price"],
                                        v["Selling Price"], v["Min Stock Level"])
        messagebox.showinfo("Success", "Product updated.")
        self._refresh_all()

    @handle_errors
    def _delete_product(self):
        code = self.entries["Code"].get().strip()
        if not code:
            raise InventoryError("Select a product in the table first.")
        if messagebox.askyesno("Confirm delete", f"Delete product {code}? This cannot be undone."):
            self.inv_manager.delete_product(code)
            self._clear_form()
            self._refresh_all()

    def _clear_form(self):
        for name, entry in self.entries.items():
            entry.delete(0, "end")
        self.entries["Min Stock Level"].insert(0, "5")

    def _on_product_selected(self, _event=None):
        selected = self.tree_inventory.selection()
        if not selected:
            return
        product = self.inv_manager.get_product(selected[0])  # the row id is the product code
        if product is None:
            return
        values = [product.code, product.name, product.category, product.cost_price,
                  product.selling_price, product.stock_qty, product.min_stock_level]
        for name, value in zip(self.fields, values):
            self.entries[name].delete(0, "end")
            self.entries[name].insert(0, str(value))

    def _refresh_inventory_table(self):
        term = self.search_var.get().strip()
        products = self.inv_manager.search_products(term) if term else self.inv_manager.get_all_products()
        rows = [(p.code, p.name, p.category, money(p.cost_price), money(p.selling_price),
                 f"{p.margin_percent()}%", p.stock_qty, p.min_stock_level) for p in products]
        tags = ["low" if p.is_low_stock() else "" for p in products]
        self._fill_tree(self.tree_inventory, rows, tags, iids=[p.code for p in products])

    # -------------------------------------------------------------- SALES TAB
    def _setup_sales_tab(self):
        form = ttk.LabelFrame(self.sales_tab, text="Record New Sale")
        form.pack(fill="x", padx=10, pady=10)
        ttk.Label(form, text="Product:").grid(row=0, column=0, padx=5, pady=5, sticky="w")
        self.sale_product = ttk.Combobox(form, width=36, state="readonly")
        self.sale_product.grid(row=0, column=1, padx=5, pady=5)
        self.sale_product.bind("<<ComboboxSelected>>", self._on_sale_product_selected)
        ttk.Label(form, text="Quantity:").grid(row=0, column=2, padx=5, pady=5)
        self.sale_qty_ent = ttk.Entry(form, width=8)
        self.sale_qty_ent.grid(row=0, column=3, padx=5, pady=5)
        self.sale_qty_ent.insert(0, "1")
        ttk.Button(form, text="Complete Sale", command=self._record_sale).grid(row=0, column=4, padx=10, pady=5)
        self.sale_info = ttk.Label(form, text="Choose a product to see its price and stock.", foreground=GREY)
        self.sale_info.grid(row=1, column=0, columnspan=5, sticky="w", padx=5, pady=(0, 5))

        box = ttk.LabelFrame(self.sales_tab, text="Today's Sales")
        box.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.tree_today = self._make_tree(box, ("No.", "Product", "Qty", "Total", "Date"), (50, 260, 60, 120, 160))

    def _on_sale_product_selected(self, _event=None):
        product = self.inv_manager.get_product(self._code_of(self.sale_product.get()))
        if product:
            self.sale_info.config(text=f"Price: {money(product.selling_price)}   |   In stock: {product.stock_qty}")

    @handle_errors
    def _record_sale(self):
        code = self._code_of(self.sale_product.get())
        if not code:
            raise InventoryError("Choose a product first.")
        product = self.inv_manager.get_product(code)
        if product is None:
            raise InventoryError("Product not found.")
        sale = Sale(code, self.sale_qty_ent.get(), product.selling_price, product.cost_price)
        self.inv_manager.record_sale(sale)
        self.sale_qty_ent.delete(0, "end")
        self.sale_qty_ent.insert(0, "1")
        self._refresh_all()
        self._show_receipt(Receipt(sale, product.name, SHOP_NAME))
        self._on_sale_product_selected()

    def _show_receipt(self, receipt: Receipt):
        text = receipt.render()
        win = tk.Toplevel(self)
        win.title("Receipt")
        box = tk.Text(win, width=44, height=14, font=("Courier", 10))
        box.insert("1.0", text)
        box.config(state="disabled")
        box.pack(padx=10, pady=10)
        buttons = ttk.Frame(win)
        buttons.pack(pady=(0, 10))

        def save():
            path = filedialog.asksaveasfilename(defaultextension=".txt", filetypes=[("Text file", "*.txt")],
                                                initialfile=f"receipt_{datetime.now():%Y%m%d_%H%M%S}.txt")
            if path:
                with open(path, "w", encoding="utf-8") as handle:
                    handle.write(text)

        ttk.Button(buttons, text="Save receipt", command=save).pack(side="left", padx=5)
        ttk.Button(buttons, text="Close", command=win.destroy).pack(side="left", padx=5)

    # ---------------------------------------------------------- PURCHASES TAB
    def _setup_purchases_tab(self):
        form = ttk.LabelFrame(self.purchases_tab, text="Record Stock Purchase (restock)")
        form.pack(fill="x", padx=10, pady=10)
        ttk.Label(form, text="Product:").grid(row=0, column=0, padx=5, pady=5, sticky="w")
        self.purchase_product = ttk.Combobox(form, width=36, state="readonly")
        self.purchase_product.grid(row=0, column=1, padx=5, pady=5)
        self.purchase_product.bind("<<ComboboxSelected>>", self._on_purchase_product_selected)
        ttk.Label(form, text="Quantity:").grid(row=0, column=2, padx=5, pady=5)
        self.purchase_qty = ttk.Entry(form, width=8)
        self.purchase_qty.grid(row=0, column=3, padx=5, pady=5)
        ttk.Label(form, text="Unit cost (UGX):").grid(row=0, column=4, padx=5, pady=5)
        self.purchase_cost = ttk.Entry(form, width=12)
        self.purchase_cost.grid(row=0, column=5, padx=5, pady=5)
        ttk.Button(form, text="Record Purchase", command=self._record_purchase).grid(row=0, column=6, padx=10, pady=5)

        box = ttk.LabelFrame(self.purchases_tab, text="Purchase History")
        box.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.tree_purchases = self._make_tree(box, ("No.", "Product", "Qty", "Total cost", "Date"), (50, 260, 60, 120, 160))

    def _on_purchase_product_selected(self, _event=None):
        product = self.inv_manager.get_product(self._code_of(self.purchase_product.get()))
        if product:
            self.purchase_cost.delete(0, "end")
            self.purchase_cost.insert(0, f"{product.cost_price:g}")

    @handle_errors
    def _record_purchase(self):
        code = self._code_of(self.purchase_product.get())
        if not code:
            raise InventoryError("Choose a product first.")
        purchase = Purchase(code, self.purchase_qty.get(), self.purchase_cost.get())
        self.inv_manager.record_purchase(purchase)
        messagebox.showinfo("Success", f"Stock updated: {purchase.describe()}.")
        self.purchase_qty.delete(0, "end")
        self._refresh_all()

    # ----------------------------------------------------------- EXPENSES TAB
    def _setup_expenses_tab(self):
        form = ttk.LabelFrame(self.expenses_tab, text="Record Operating Expense (rent, transport, wages...)")
        form.pack(fill="x", padx=10, pady=10)
        ttk.Label(form, text="Description:").grid(row=0, column=0, padx=5, pady=5)
        self.expense_title = ttk.Entry(form, width=36)
        self.expense_title.grid(row=0, column=1, padx=5, pady=5)
        ttk.Label(form, text="Amount (UGX):").grid(row=0, column=2, padx=5, pady=5)
        self.expense_amount = ttk.Entry(form, width=14)
        self.expense_amount.grid(row=0, column=3, padx=5, pady=5)
        ttk.Button(form, text="Record Expense", command=self._record_expense).grid(row=0, column=4, padx=10, pady=5)

        box = ttk.LabelFrame(self.expenses_tab, text="Expense History")
        box.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.tree_expenses = self._make_tree(box, ("No.", "Description", "Amount", "Date"), (50, 320, 120, 160))

    @handle_errors
    def _record_expense(self):
        expense = Expense(self.expense_title.get(), self.expense_amount.get())
        self.inv_manager.record_expense(expense)
        self.expense_title.delete(0, "end")
        self.expense_amount.delete(0, "end")
        self._refresh_all()

    # ------------------------------------------------------------ REPORTS TAB
    REPORTS = ["Low stock", "Sales history", "Purchase history", "Expense history",
               "Top selling products", "Stock value"]

    def _setup_reports_tab(self):
        bar = ttk.LabelFrame(self.reports_tab, text="Choose a report")
        bar.pack(fill="x", padx=10, pady=10)
        ttk.Label(bar, text="Report:").grid(row=0, column=0, padx=5, pady=5)
        self.report_choice = ttk.Combobox(bar, values=self.REPORTS, state="readonly", width=22)
        self.report_choice.current(0)
        self.report_choice.grid(row=0, column=1, padx=5)
        ttk.Label(bar, text="From (YYYY-MM-DD):").grid(row=0, column=2, padx=5)
        self.report_from = ttk.Entry(bar, width=12)
        self.report_from.grid(row=0, column=3, padx=5)
        ttk.Label(bar, text="To:").grid(row=0, column=4, padx=5)
        self.report_to = ttk.Entry(bar, width=12)
        self.report_to.grid(row=0, column=5, padx=5)
        ttk.Button(bar, text="Show", command=self._show_report).grid(row=0, column=6, padx=8)
        ttk.Button(bar, text="Export CSV", command=self._export_report).grid(row=0, column=7, padx=2)
        ttk.Button(bar, text="This month", command=self._set_this_month).grid(row=0, column=8, padx=8)

        self.report_holder = ttk.Frame(self.reports_tab)
        self.report_holder.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.tree_report = None
        self._report_headers, self._report_rows = [], []

    def _set_this_month(self):
        first = datetime.now().replace(day=1).strftime("%Y-%m-%d")
        for entry, value in ((self.report_from, first), (self.report_to, today())):
            entry.delete(0, "end")
            entry.insert(0, value)

    def _report_data(self):
        start, end = self.report_from.get().strip(), self.report_to.get().strip()
        for label, value in (("From", start), ("To", end)):
            if value:
                try:
                    datetime.strptime(value, "%Y-%m-%d")
                except ValueError:
                    raise InventoryError(f"'{label}' date must look like 2026-12-31.")
        choice = self.report_choice.get()
        r = self.report_gen
        if choice == "Low stock":
            return ["Code", "Product", "In stock", "Minimum"], r.get_low_stock_report()
        if choice == "Sales history":
            return ["No.", "Product", "Qty", "Total (UGX)", "Date"], r.get_sales_history(start, end)
        if choice == "Purchase history":
            return ["No.", "Product", "Qty", "Total cost (UGX)", "Date"], r.get_purchase_history(start, end)
        if choice == "Expense history":
            return ["No.", "Description", "Amount (UGX)", "Date"], r.get_expense_history(start, end)
        if choice == "Top selling products":
            return ["Product", "Units sold", "Revenue (UGX)", "Profit (UGX)"], r.get_top_products(10, start, end)
        units, at_cost, at_price = r.get_inventory_value()
        return ["Measure", "Value"], [("Units in stock", f"{units:,}"), ("Value at cost", money(at_cost)),
                                       ("Value at selling price", money(at_price)),
                                       ("Potential gross profit", money(at_price - at_cost))]

    @handle_errors
    def _show_report(self):
        headers, rows = self._report_data()
        self._report_headers, self._report_rows = headers, rows
        if self.tree_report is not None:
            self.tree_report.master.destroy()
        self.tree_report = self._make_tree(self.report_holder, tuple(headers), [140] * len(headers))
        self._fill_tree(self.tree_report, rows)
        self.status_var.set(f"{self.report_choice.get()}: {len(rows)} row(s) shown.")

    @handle_errors
    def _export_report(self):
        if not self._report_headers:
            self._show_report()
        if not self._report_headers:
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV file", "*.csv")],
                                            initialfile=f"{self.report_choice.get().replace(' ', '_').lower()}.csv")
        if path:
            ReportGenerator.export_csv(path, self._report_headers, self._report_rows)
            messagebox.showinfo("Exported", f"Report saved to:\n{path}")

    # ----------------------------------------------------------- FINANCIALS TAB
    def _setup_financials_tab(self):
        top = ttk.LabelFrame(self.financials_tab, text="Financial Performance Summary")
        top.pack(fill="x", padx=15, pady=10)
        filt = ttk.Frame(top)
        filt.pack(fill="x", padx=10, pady=5)
        ttk.Label(filt, text="From (YYYY-MM-DD):").pack(side="left")
        self.fin_from = ttk.Entry(filt, width=12)
        self.fin_from.pack(side="left", padx=5)
        ttk.Label(filt, text="To:").pack(side="left")
        self.fin_to = ttk.Entry(filt, width=12)
        self.fin_to.pack(side="left", padx=5)
        ttk.Label(filt, text="Chart by:").pack(side="left", padx=(15, 0))
        self.fin_period = ttk.Combobox(filt, values=list(ProfitCalculator.PERIOD_FORMATS), state="readonly", width=9)
        self.fin_period.current(2)
        self.fin_period.pack(side="left", padx=5)
        ttk.Button(filt, text="Refresh", command=self._refresh_financials).pack(side="left", padx=10)
        ttk.Button(filt, text="All time", command=self._clear_fin_dates).pack(side="left")

        self.lbl_revenue = ttk.Label(top, text="", font=("Helvetica", 11))
        self.lbl_cogs = ttk.Label(top, text="", font=("Helvetica", 11))
        self.lbl_gross = ttk.Label(top, text="", font=("Helvetica", 11, "bold"))
        self.lbl_expenses = ttk.Label(top, text="", font=("Helvetica", 11))
        self.lbl_net = ttk.Label(top, text="", font=("Helvetica", 14, "bold"))
        for lbl in (self.lbl_revenue, self.lbl_cogs, self.lbl_gross, self.lbl_expenses, self.lbl_net):
            lbl.pack(anchor="w", padx=10, pady=2)

        chart_box = ttk.LabelFrame(self.financials_tab, text="Net profit per period (green = profit, red = loss)")
        chart_box.pack(fill="both", expand=True, padx=15, pady=(0, 10))
        self.canvas = tk.Canvas(chart_box, background="white", height=240, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True, padx=5, pady=5)
        self.canvas.bind("<Configure>", lambda _e: self._draw_chart())

    def _clear_fin_dates(self):
        self.fin_from.delete(0, "end")
        self.fin_to.delete(0, "end")
        self._refresh_financials()

    @handle_errors
    def _refresh_financials(self):
        start, end = self.fin_from.get().strip(), self.fin_to.get().strip()
        for value in (start, end):
            if value:
                try:
                    datetime.strptime(value, "%Y-%m-%d")
                except ValueError:
                    raise InventoryError("Dates must look like 2026-12-31.")
        s = self.profit_calc.get_financial_summary(start, end)
        self.lbl_revenue.config(text=f"Total Revenue: {money(s['revenue'])}")
        self.lbl_cogs.config(text=f"Cost of Goods Sold (COGS): {money(s['cogs'])}")
        self.lbl_gross.config(text=f"Gross Profit: {money(s['gross_profit'])}")
        self.lbl_expenses.config(text=f"Operating Expenses: {money(s['expenses'])}")
        self.lbl_net.config(text=f"Net Profit: {money(s['net_profit'])}",
                            foreground=GREEN if s["net_profit"] >= 0 else RED)
        self._chart_rows = self.profit_calc.get_profit_by_period(self.fin_period.get() or "Monthly", start, end)
        self._draw_chart()

    def _draw_chart(self):
        """Draw a simple bar chart of net profit per period on the canvas."""
        c = self.canvas
        c.delete("all")
        width, height = max(c.winfo_width(), 300), max(c.winfo_height(), 160)
        rows = self._chart_rows[-12:]
        if not rows:
            c.create_text(width / 2, height / 2, text="No sales or expenses recorded yet.", fill=GREY)
            return
        left, right, top, bottom = 90, 20, 20, 35
        values = [r[4] for r in rows]
        high, low = max(max(values), 0), min(min(values), 0)
        span = (high - low) or 1
        plot_h, plot_w = height - top - bottom, width - left - right
        zero_y = top + plot_h * high / span
        c.create_line(left, zero_y, width - right, zero_y, fill=GREY)
        c.create_text(left - 8, zero_y, text="0", anchor="e", fill=GREY)
        c.create_text(left - 8, top, text=f"{high:,.0f}", anchor="e", fill=GREY)
        if low < 0:
            c.create_text(left - 8, top + plot_h, text=f"{low:,.0f}", anchor="e", fill=GREY)
        slot = plot_w / len(rows)
        bar_w = min(slot * 0.6, 60)
        for i, (period, _rev, _cogs, _exp, net) in enumerate(rows):
            x_mid = left + slot * (i + 0.5)
            y_val = zero_y - plot_h * net / span
            c.create_rectangle(x_mid - bar_w / 2, min(zero_y, y_val), x_mid + bar_w / 2, max(zero_y, y_val),
                               fill=GREEN if net >= 0 else RED, outline="")
            c.create_text(x_mid, height - bottom + 14, text=period, fill=GREY, font=("Helvetica", 8))

    # -------------------------------------------------------------- REFRESHING
    def _refresh_all(self):
        """Reload every table, dropdown and figure after any change."""
        self._refresh_inventory_table()
        choices = self._product_choices()
        self.sale_product["values"] = choices
        self.purchase_product["values"] = choices
        self._fill_tree(self.tree_today, self.report_gen.get_sales_history(today(), today()))
        self._fill_tree(self.tree_purchases, self.report_gen.get_purchase_history())
        self._fill_tree(self.tree_expenses, self.report_gen.get_expense_history())
        self._refresh_financials()
        self._update_status_bar()

    def _update_status_bar(self):
        low = self.report_gen.get_low_stock_report()
        if low:
            names = ", ".join(row[1] for row in low[:4]) + ("..." if len(low) > 4 else "")
            self.status_var.set(f"Warning: {len(low)} product(s) at or below minimum stock: {names}")
            self.status_lbl.config(foreground=RED)
        else:
            self.status_var.set("All products are above their minimum stock level.")
            self.status_lbl.config(foreground=GREEN)
