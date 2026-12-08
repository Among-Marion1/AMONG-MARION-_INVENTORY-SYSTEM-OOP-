"""Headless check of the interface logic (gui.py) using a fake tkinter.

It fills the forms and presses the buttons of every tab without opening a window,
so it runs on any computer. Run from the inventory_system folder:

    python tests/gui_logic_check.py
"""
import sys, types, os, tempfile
calls = {"info": [], "warn": [], "error": [], "yesno": True}

class Stub:
    def __init__(self, *a, **k): self._kids=[]; self._text=""; self._opts=k; self._vals={}
    def __getattr__(self, name):
        if name.startswith('__'): raise AttributeError(name)
        return lambda *a, **k: None
    def __setitem__(self, k, v): self._vals[k] = v
    def __getitem__(self, k): return self._vals.get(k)
class Entry(Stub):
    def get(self): return self._text
    def insert(self, i, t): self._text += str(t)
    def delete(self, a, b=None): self._text = ""
    def bind(self,*a,**k): pass
class Combobox(Entry):
    def __init__(self,*a,**k): super().__init__(*a,**k); self._vals={"values": k.get("values", ())}
    def current(self, i=0): self._text = self._vals["values"][i]
    def set(self, v): self._text = v
class Var:
    def __init__(self,*a,**k): self.v=""
    def get(self): return self.v
    def set(self,v): self.v=v
class Tree(Stub):
    master = Stub()
    def __init__(self,*a,**k): super().__init__(*a,**k); self.rows={}; self.order=[]; self.sel=()
    def insert(self, parent, idx, iid=None, values=(), tags=()):
        iid = iid or f"I{len(self.order)}"; self.rows[iid]=(values,tags); self.order.append(iid); return iid
    def delete(self, i): self.order.remove(i); self.rows.pop(i)
    def get_children(self, *a): return tuple(self.order)
    def selection(self): return self.sel
    def item(self, i): return {"values": self.rows[i][0]}
class Canvas(Stub):
    def winfo_width(self): return 800
    def winfo_height(self): return 300
tk = types.ModuleType("tkinter"); ttk = types.ModuleType("tkinter.ttk"); mb = types.ModuleType("tkinter.messagebox"); fd = types.ModuleType("tkinter.filedialog")
tk.Tk = Stub; tk.Toplevel = Stub; tk.Text = Stub; tk.StringVar = Var; tk.Canvas = Canvas
for n in ("Frame","Label","Button","Scrollbar","Notebook","LabelFrame"): setattr(ttk, n, Stub)
ttk.Entry = Entry; ttk.Combobox = Combobox; ttk.Treeview = Tree
mb.showinfo = lambda t, m: calls["info"].append(m); mb.showwarning = lambda t, m: calls["warn"].append(m)
mb.showerror = lambda t, m: calls["error"].append(m); mb.askyesno = lambda *a: calls["yesno"]
fd.asksaveasfilename = lambda **k: ""
tk.ttk, tk.messagebox, tk.filedialog = ttk, mb, fd
sys.modules.update({"tkinter": tk, "tkinter.ttk": ttk, "tkinter.messagebox": mb, "tkinter.filedialog": fd})
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import gui

def fill(app, **vals):
    for k, v in vals.items():
        app.entries[k].delete(0); app.entries[k].insert(0, v)

tmp = tempfile.mkdtemp()
app = gui.ApplicationGUI(os.path.join(tmp, "g.db"))
def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name); 
    if not cond: check.failed += 1
check.failed = 0
check("startup, no errors", not calls["error"] and not calls["warn"])
fill(app, **{"Code": "001", "Name": "Maxi dress", "Category": "Dresses", "Cost Price": "30000", "Selling Price": "45000", "Opening Stock": "10", "Min Stock Level": "3"})
app._add_product()
check("register product", len(app.tree_inventory.order) == 1 and "001" in app.tree_inventory.order and not calls["error"])
fill(app, **{"Code": "001", "Name": "Dup", "Category": "x", "Cost Price": "1", "Selling Price": "2", "Opening Stock": "1"})
app._add_product()
check("duplicate -> friendly warning", any("already exists" in m for m in calls["warn"]))
app._clear_form(); fill(app, **{"Code": "002", "Name": "Scarf", "Category": "Acc", "Cost Price": "abc", "Selling Price": "2", "Opening Stock": "1"})
app._add_product()
check("text in price -> friendly warning", any("must be a number" in m for m in calls["warn"]))
app._clear_form(); fill(app, **{"Code": "003", "Name": "Heels", "Category": "Shoes", "Cost Price": "20000", "Selling Price": "35000", "Opening Stock": "-4"})
app._add_product()
check("negative stock -> warning", any("cannot be negative" in m for m in calls["warn"]))
app.tree_inventory.sel = ("001",); app._on_product_selected()
check("select fills form with exact code", app.entries["Code"].get() == "001" and app.entries["Selling Price"].get() == "45000.0")
app.sale_product.set(app._product_choices()[0]); app.sale_qty_ent.delete(0); app.sale_qty_ent.insert(0, "4")
app._record_sale()
check("sale recorded, stock 6", app.inv_manager.get_product("001").stock_qty == 6 and len(app.tree_today.order) == 1)
app.sale_qty_ent.delete(0); app.sale_qty_ent.insert(0, "99"); n=len(calls["warn"]); app._record_sale()
check("oversell warning", len(calls["warn"]) == n + 1 and "Only 6 available" in calls["warn"][-1])
app.sale_qty_ent.delete(0); app.sale_qty_ent.insert(0, "3"); app._record_sale()
check("low stock turns status red", "Warning" in app.status_var.get())
app.purchase_product.set(app._product_choices()[0]); app.purchase_qty.insert(0, "20"); app.purchase_cost.insert(0, "30000")
app._record_purchase()
check("purchase restocks", app.inv_manager.get_product("001").stock_qty == 23 and len(app.tree_purchases.order) == 1)
check("status back to ok", "above" in app.status_var.get())
app.expense_title.insert(0, "Rent"); app.expense_amount.insert(0, "100000"); app._record_expense()
check("expense listed", len(app.tree_expenses.order) == 1)
app.expense_title.insert(0, "Bad"); app.expense_amount.delete(0); app.expense_amount.insert(0, "-5"); app._record_expense()
check("negative expense warning", any("positive" in m for m in calls["warn"]))
for r in gui.ApplicationGUI.REPORTS:
    app.report_choice.set(r); app._show_report()
check("all reports render", not calls["error"])
app.report_from.insert(0, "2026-13-45"); app._show_report()
check("bad date -> warning", any("date must look like" in m for m in calls["warn"]))
app.fin_period.set("Weekly"); app._refresh_financials(); app._draw_chart()
check("chart drawn without error", not calls["error"])
app.tree_inventory.sel = ("001",)
app._on_product_selected(); app.entries["Name"].delete(0); app.entries["Name"].insert(0, "Long dress"); app._update_product()
check("update product", app.inv_manager.get_product("001").name == "Long dress")
app._delete_product()
check("delete blocked when product has sales", any("cannot be deleted" in m for m in calls["warn"]))
print("ERRORS:", calls["error"]); print("FAILED:", check.failed)

sys.exit(1 if check.failed else 0)
