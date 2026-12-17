-- money is stored as integer cents
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN('owner','cashier')), active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS categories(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS suppliers(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, phone TEXT);
CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY, name TEXT NOT NULL, barcode TEXT UNIQUE NOT NULL, category_id INTEGER REFERENCES categories(id), brand TEXT, description TEXT, avg_cost INTEGER NOT NULL DEFAULT 0, price INTEGER NOT NULL CHECK(price>=0), stock INTEGER NOT NULL DEFAULT 0 CHECK(stock>=0), min_stock INTEGER NOT NULL DEFAULT 0, supplier_id INTEGER REFERENCES suppliers(id), added_at TEXT DEFAULT (datetime('now','localtime')), active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS stock_purchases(id INTEGER PRIMARY KEY, supplier_id INTEGER REFERENCES suppliers(id), user_id INTEGER NOT NULL REFERENCES users(id), at TEXT DEFAULT (datetime('now','localtime')));
CREATE TABLE IF NOT EXISTS stock_purchase_items(id INTEGER PRIMARY KEY, purchase_id INTEGER NOT NULL REFERENCES stock_purchases(id), product_id INTEGER NOT NULL REFERENCES products(id), qty INTEGER NOT NULL CHECK(qty>0), unit_cost INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS stock_movements(id INTEGER PRIMARY KEY, product_id INTEGER NOT NULL REFERENCES products(id), change INTEGER NOT NULL, reason TEXT NOT NULL, ref_id INTEGER, at TEXT DEFAULT (datetime('now','localtime')));
CREATE TABLE IF NOT EXISTS sales(id INTEGER PRIMARY KEY, invoice TEXT UNIQUE, user_id INTEGER NOT NULL REFERENCES users(id), at TEXT DEFAULT (datetime('now','localtime')), subtotal INTEGER NOT NULL, discount INTEGER NOT NULL, total INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'completed');
CREATE INDEX IF NOT EXISTS sales_at ON sales(at);
CREATE TABLE IF NOT EXISTS sale_items(id INTEGER PRIMARY KEY, sale_id INTEGER NOT NULL REFERENCES sales(id), product_id INTEGER NOT NULL REFERENCES products(id), name TEXT NOT NULL, qty INTEGER NOT NULL, unit_cost INTEGER NOT NULL, unit_price INTEGER NOT NULL, discount INTEGER NOT NULL, revenue INTEGER NOT NULL, cost INTEGER NOT NULL, profit INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS payments(id INTEGER PRIMARY KEY, sale_id INTEGER NOT NULL REFERENCES sales(id), method TEXT NOT NULL, paid INTEGER NOT NULL, change INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS discounts(id INTEGER PRIMARY KEY, name TEXT, scope TEXT, target_id INTEGER, kind TEXT, value INTEGER, starts TEXT, ends TEXT, active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS expenses(id INTEGER PRIMARY KEY, category TEXT NOT NULL, description TEXT, amount INTEGER NOT NULL CHECK(amount>0), date TEXT NOT NULL, method TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS returns(id INTEGER PRIMARY KEY, sale_id INTEGER NOT NULL REFERENCES sales(id), user_id INTEGER REFERENCES users(id), at TEXT, refund INTEGER);
CREATE TABLE IF NOT EXISTS return_items(id INTEGER PRIMARY KEY, return_id INTEGER NOT NULL REFERENCES returns(id), sale_item_id INTEGER NOT NULL REFERENCES sale_items(id), qty INTEGER, restock INTEGER);
CREATE TABLE IF NOT EXISTS business_settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS audit_logs(id INTEGER PRIMARY KEY, user_id INTEGER, action TEXT, detail TEXT, at TEXT DEFAULT (datetime('now','localtime')));
INSERT OR IGNORE INTO business_settings VALUES('shop_name','My Shop'),('address','Shop address'),('phone','000 000 0000'),('cashier_max_discount_pct','10');
