# Smart Shop (version 1)

## Run
    pip install flask
    python app.py
Run from this folder, then open http://127.0.0.1:5000. The owner password is printed on first run.
The database (shop.db) is created automatically. To back up, stop the app and copy shop.db.

## First use
1. Products: add a product, then receive stock (this sets its cost).
2. Point of sale: scan (USB scanners type the code and press Enter), then F9.
Shop name and address: edit the business_settings table (for example with DB Browser for SQLite).

## Architecture
Browser (static/index.html) -> Flask REST API (app.py) -> SQLite (schema.sql).

## Not built yet
Product edit/delete, categories, promotions, returns/refunds, sales history and reprint,
charts and dashboard, weekly/monthly analytics, PDF/Excel export, barcode labels, backup screen.
Local use only: add HTTPS, login rate limiting and a production server before putting it online.
