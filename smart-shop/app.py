import os, secrets, sqlite3, sys, threading, webbrowser
from contextlib import contextmanager
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from functools import wraps
from flask import Flask, request, session, jsonify, g
from werkzeug.security import generate_password_hash as hashpw, check_password_hash

FROZEN = getattr(sys, "frozen", False)
BASE = sys._MEIPASS if FROZEN else os.path.dirname(os.path.abspath(__file__))  # bundled files
DATA = os.path.dirname(sys.executable) if FROZEN else BASE  # shop.db stays beside the .exe
app = Flask(__name__, static_folder=os.path.join(BASE, "static"))
app.config.update(SESSION_COOKIE_SAMESITE="Strict")

def connect():
    c = sqlite3.connect(os.path.join(DATA, "shop.db"), isolation_level=None, timeout=10)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    return c

def init():
    c = connect()
    c.executescript(open(os.path.join(BASE, "schema.sql"), encoding="utf-8").read())
    c.execute("INSERT OR IGNORE INTO business_settings VALUES('secret',?)", (secrets.token_hex(32),))
    app.secret_key = c.execute("SELECT value FROM business_settings WHERE key='secret'").fetchone()[0]
    if not c.execute("SELECT 1 FROM users").fetchone():
        pw = secrets.token_urlsafe(9)
        c.execute("INSERT INTO users(username,password_hash,role) VALUES('owner',?,'owner')", (hashpw(pw),))
        print(f"\n  First run. Username: owner   Password: {pw}\n  Write it down, it is shown only once.\n")
    c.close()

def db():
    if "db" not in g: g.db = connect()
    return g.db

@app.teardown_appcontext
def close(_):
    if "db" in g: g.db.close()

@contextmanager
def tx():
    c = db()
    c.execute("BEGIN IMMEDIATE")
    try:
        yield c
        c.execute("COMMIT")
    except BaseException:
        c.execute("ROLLBACK")
        raise

class Bad(Exception): pass

@app.errorhandler(Bad)
@app.errorhandler(ValueError)
@app.errorhandler(KeyError)
@app.errorhandler(TypeError)
@app.errorhandler(InvalidOperation)
@app.errorhandler(sqlite3.IntegrityError)
def bad(e):
    msg = str(e) if isinstance(e, Bad) else "Check the values: something is missing, invalid or already used."
    return jsonify(error=msg), 400

def auth(*roles):
    def deco(f):
        @wraps(f)
        def inner(*a, **k):
            u = db().execute("SELECT * FROM users WHERE id=? AND active=1", (session.get("uid"),)).fetchone()
            if not u: return jsonify(error="Please sign in."), 401
            if roles and u["role"] not in roles: return jsonify(error="Owner access only."), 403
            if request.method == "POST" and not request.is_json: return jsonify(error="JSON required."), 415
            g.user = u
            return f(*a, **k)
        return inner
    return deco

def money(v):
    d = Decimal(str(v or 0))
    if not d.is_finite() or d < 0: raise Bad("Amounts must be zero or more.")
    return int((d * 100).quantize(Decimal(1), ROUND_HALF_UP))

def whole(v, low=0):
    n = int(str(v))
    if n < low: raise Bad(f"Quantity must be at least {low}.")
    return n

def log(c, action, detail=""):
    c.execute("INSERT INTO audit_logs(user_id,action,detail) VALUES(?,?,?)", (g.user["id"], action, detail))

def rows(sql, *a):
    return [dict(r) for r in db().execute(sql, a)]

@app.get("/")
def home(): return app.send_static_file("index.html")

@app.post("/api/login")
def login():
    d = request.get_json()
    u = db().execute("SELECT * FROM users WHERE username=? AND active=1", (d["username"],)).fetchone()
    if not u or not check_password_hash(u["password_hash"], d["password"]): raise Bad("Wrong username or password.")
    session.clear(); session["uid"] = u["id"]
    return jsonify(role=u["role"], name=u["username"])

@app.post("/api/logout")
def logout():
    session.clear(); return jsonify(ok=True)

@app.get("/api/products")
@auth()
def products():
    q = f"%{request.args.get('q','')}%"
    out = rows("SELECT id,name,barcode,price,stock,min_stock,avg_cost FROM products WHERE active=1 AND (name LIKE ? OR barcode LIKE ?) ORDER BY name", q, q)
    if g.user["role"] != "owner":
        for p in out: del p["avg_cost"]
    return jsonify(out)

@app.post("/api/products")
@auth("owner")
def add_product():
    d = request.get_json()
    name, code = d["name"].strip(), d["barcode"].strip()
    if not name or not code: raise Bad("Name and barcode are required.")
    with tx() as c:
        c.execute("INSERT INTO products(name,barcode,price,min_stock) VALUES(?,?,?,?)", (name, code, money(d["price"]), whole(d["min_stock"])))
        log(c, "add_product", code)
    return jsonify(message="Product added. Receive stock to set its cost.")

@app.post("/api/purchases")
@auth("owner")
def purchase():
    d = request.get_json()
    qty, cost = whole(d["qty"], 1), money(d["cost"])
    with tx() as c:
        p = c.execute("SELECT * FROM products WHERE barcode=?", (d["barcode"].strip(),)).fetchone()
        if not p: raise Bad("No product has that barcode.")
        sup = d.get("supplier", "").strip() or "Unknown"
        c.execute("INSERT OR IGNORE INTO suppliers(name) VALUES(?)", (sup,))
        sid = c.execute("SELECT id FROM suppliers WHERE name=?", (sup,)).fetchone()[0]
        pid = c.execute("INSERT INTO stock_purchases(supplier_id,user_id) VALUES(?,?)", (sid, g.user["id"])).lastrowid
        c.execute("INSERT INTO stock_purchase_items(purchase_id,product_id,qty,unit_cost) VALUES(?,?,?,?)", (pid, p["id"], qty, cost))
        total = p["stock"] + qty
        avg = (p["stock"] * p["avg_cost"] + qty * cost + total // 2) // total  # weighted average
        c.execute("UPDATE products SET stock=?, avg_cost=?, supplier_id=? WHERE id=?", (total, avg, sid, p["id"]))
        c.execute("INSERT INTO stock_movements(product_id,change,reason,ref_id) VALUES(?,?,'purchase',?)", (p["id"], qty, pid))
        log(c, "purchase", p["barcode"])
    return jsonify(message="Stock received.")

@app.post("/api/sales")
@auth()
def sale():
    d = request.get_json()
    method = d["method"]
    if method not in ("cash", "card", "other"): raise Bad("Choose a payment method.")
    with tx() as c:
        lines, seen = [], set()
        for i in d["items"]:
            p = c.execute("SELECT * FROM products WHERE id=? AND active=1", (i["id"],)).fetchone()
            if not p or p["id"] in seen: raise Bad("Invalid cart. Clear it and scan again.")
            seen.add(p["id"])
            qty, disc = whole(i["qty"], 1), money(i.get("discount"))
            gross = p["price"] * qty
            if disc > gross: raise Bad("Discount is larger than the item total.")
            if not p["avg_cost"]: raise Bad(f"Receive stock for {p['name']} first so profit is correct.")
            lines.append(dict(p=p, qty=qty, disc=disc, net=gross - disc))
        if not lines: raise Bad("The cart is empty.")
        subtotal = sum(l["p"]["price"] * l["qty"] for l in lines)
        net = sum(l["net"] for l in lines)
        bill = money(d.get("bill_discount"))
        if bill > net: raise Bad("Bill discount is larger than the bill.")
        discount, total = subtotal - net + bill, net - bill
        limit = int(c.execute("SELECT value FROM business_settings WHERE key='cashier_max_discount_pct'").fetchone()[0])
        if g.user["role"] == "cashier" and discount * 100 > subtotal * limit:
            raise Bad(f"Cashiers can discount up to {limit}%.")
        paid = money(d.get("paid")) if method == "cash" else total
        if paid < total: raise Bad("Payment is less than the bill.")
        sid = c.execute("INSERT INTO sales(user_id,subtotal,discount,total) VALUES(?,?,?,?)", (g.user["id"], subtotal, discount, total)).lastrowid
        invoice = f"INV-{sid:06d}"
        c.execute("UPDATE sales SET invoice=? WHERE id=?", (invoice, sid))
        left, left_net = bill, net
        for l in lines:
            p, qty = l["p"], l["qty"]
            share = left * l["net"] // left_net if left_net else 0  # spread bill discount
            left -= share; left_net -= l["net"]
            revenue, cost = l["net"] - share, p["avg_cost"] * qty
            if not c.execute("UPDATE products SET stock=stock-? WHERE id=? AND stock>=?", (qty, p["id"], qty)).rowcount:
                raise Bad(f"Only {p['stock']} of {p['name']} in stock.")
            c.execute("INSERT INTO sale_items(sale_id,product_id,name,qty,unit_cost,unit_price,discount,revenue,cost,profit) VALUES(?,?,?,?,?,?,?,?,?,?)",
                      (sid, p["id"], p["name"], qty, p["avg_cost"], p["price"], l["disc"] + share, revenue, cost, revenue - cost))
            c.execute("INSERT INTO stock_movements(product_id,change,reason,ref_id) VALUES(?,?,'sale',?)", (p["id"], -qty, sid))
        c.execute("INSERT INTO payments(sale_id,method,paid,change) VALUES(?,?,?,?)", (sid, method, paid, paid - total))
        log(c, "sale", invoice)
    shop = {r["key"]: r["value"] for r in rows("SELECT * FROM business_settings WHERE key IN('shop_name','address','phone')")}
    return jsonify(invoice=invoice, shop=shop, cashier=g.user["username"], method=method, paid=paid, change=paid - total,
                   subtotal=subtotal, discount=discount, total=total,
                   at=rows("SELECT at FROM sales WHERE id=?", sid)[0]["at"],
                   items=rows("SELECT name,qty,unit_price,discount,revenue FROM sale_items WHERE sale_id=?", sid))

@app.post("/api/expenses")
@auth("owner")
def expense():
    d = request.get_json()
    day = date.fromisoformat(d["date"]).isoformat()
    with tx() as c:
        c.execute("INSERT INTO expenses(category,description,amount,date,method) VALUES(?,?,?,?,?)", (d["category"].strip() or "Other", d.get("description", ""), money(d["amount"]), day, d["method"]))
        log(c, "expense", day)
    return jsonify(message="Expense saved.")

@app.post("/api/users")
@auth("owner")
def add_user():
    d = request.get_json()
    if len(d["password"]) < 8 or not d["username"].strip(): raise Bad("Enter a username and a password of 8+ characters.")
    with tx() as c:
        c.execute("INSERT INTO users(username,password_hash,role) VALUES(?,?,'cashier')", (d["username"].strip(), hashpw(d["password"])))
        log(c, "add_cashier", d["username"])
    return jsonify(message="Cashier added.")

@app.get("/api/report")
@auth("owner")
def report():
    day = date.fromisoformat(request.args["date"]).isoformat()
    where = "s.status='completed' AND date(s.at)=?"
    items = rows(f"SELECT i.name, SUM(i.qty) qty, SUM(i.revenue) revenue, SUM(i.cost) cost, SUM(i.profit) profit FROM sale_items i JOIN sales s ON s.id=i.sale_id WHERE {where} GROUP BY i.product_id ORDER BY revenue DESC", day)
    head = rows(f"SELECT COUNT(*) bills, COALESCE(SUM(discount),0) discounts FROM sales s WHERE {where}", day)[0]
    pay = rows(f"SELECT p.method, SUM(s.total) total FROM payments p JOIN sales s ON s.id=p.sale_id WHERE {where} GROUP BY p.method", day)
    spent = rows("SELECT COALESCE(SUM(amount),0) a FROM expenses WHERE date=?", day)[0]["a"]
    sums = {k: sum(i[k] for i in items) for k in ("qty", "revenue", "cost", "profit")}
    return jsonify(items=items, payments=pay, expenses=spent, net=sums["profit"] - spent, **head, **sums)

init()
if __name__ == "__main__":
    threading.Timer(1, webbrowser.open, ["http://127.0.0.1:5000"]).start()
    app.run(port=5000)
