"""
ShopKart  --  an e-commerce website written completely in Python.

CBSE Class 12 Computer Science project
--------------------------------------
Concepts used from the syllabus:
  * Python functions, dictionaries, lists, string handling
  * SQL (CREATE TABLE, INSERT, SELECT, UPDATE, DELETE) through the sqlite3 module
  * File handling is not needed: the data lives in one database file, shop.db

Run it with:   python app.py
Then open:     http://127.0.0.1:3000
"""

import os
import sqlite3
from datetime import datetime
from functools import wraps
from hashlib import sha256
from secrets import token_hex

from flask import (
    Flask, flash, g, redirect, render_template, request, session, url_for,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "shop.db")

app = Flask(__name__)
# The secret key is used to sign the session cookie (the login + cart memory).
app.secret_key = "cbse-class-12-python-project-shopkart"


# ---------------------------------------------------------------------------
# 1. DATABASE HELPERS
# ---------------------------------------------------------------------------

def get_db():
    """Open one connection per request and store it on Flask's 'g' object."""
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row      # rows behave like dictionaries
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def run(sql, args=(), fetch=None):
    """
    Small wrapper around SQL execution.
      fetch="one"  -> return a single row
      fetch="all"  -> return a list of rows
      fetch=None   -> run INSERT / UPDATE / DELETE, commit, return new row id
    """
    db = get_db()
    cur = db.execute(sql, args)
    if fetch == "one":
        return cur.fetchone()
    if fetch == "all":
        return cur.fetchall()
    db.commit()
    return cur.lastrowid


def init_db():
    """Create the four tables (only if they do not exist) and add sample data."""
    db = sqlite3.connect(DB_PATH)
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            name      TEXT    NOT NULL,
            email     TEXT    NOT NULL UNIQUE,
            password  TEXT    NOT NULL,
            is_admin  INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS products (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            name        TEXT    NOT NULL,
            description TEXT,
            category    TEXT    NOT NULL,
            price       REAL    NOT NULL,
            stock       INTEGER NOT NULL DEFAULT 0,
            emoji       TEXT    DEFAULT '📦'
        );

        CREATE TABLE IF NOT EXISTS orders (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id    INTEGER NOT NULL,
            total      REAL    NOT NULL,
            address    TEXT    NOT NULL,
            created_at TEXT    NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS order_items (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id   INTEGER NOT NULL,
            product_id INTEGER,
            name       TEXT    NOT NULL,
            price      REAL    NOT NULL,
            qty        INTEGER NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders(id)
        );
        """
    )

    # --- sample products (added only the first time the program runs) ---
    count = db.execute("SELECT COUNT(*) FROM products").fetchone()[0]
    if count == 0:
        sample_products = [
            ("Wireless Headphones", "Over-ear, 30 hour battery, deep bass.", "Electronics", 2499.0, 12, "🎧"),
            ("Mechanical Keyboard", "Blue switches, white backlight, USB-C.", "Electronics", 3299.0, 8, "⌨️"),
            ("Smart Watch", "Heart-rate and step tracking, 7 day battery.", "Electronics", 4599.0, 6, "⌚"),
            ("Cotton T-Shirt", "100% cotton, unisex fit, four colours.", "Fashion", 699.0, 40, "👕"),
            ("Canvas Sneakers", "Lightweight everyday shoes, sizes 6-11.", "Fashion", 1899.0, 15, "👟"),
            ("Leather Wallet", "Slim bi-fold with RFID protection.", "Fashion", 999.0, 20, "👛"),
            ("Python Programming Book", "Class 12 CS reference with solved papers.", "Books", 545.0, 30, "📘"),
            ("Scientific Calculator", "991 series, allowed in board exams.", "Books", 1250.0, 18, "🧮"),
            ("Steel Water Bottle", "1 litre, keeps water cold for 12 hours.", "Home", 749.0, 25, "🥤"),
            ("Study Desk Lamp", "Three brightness levels, flexible neck.", "Home", 1199.0, 10, "💡"),
        ]
        db.executemany(
            """INSERT INTO products (name, description, category, price, stock, emoji)
               VALUES (?, ?, ?, ?, ?, ?)""",
            sample_products,
        )

    # --- default admin account ---
    admin = db.execute("SELECT id FROM users WHERE email = ?", ("admin@shopkart.in",)).fetchone()
    if admin is None:
        db.execute(
            "INSERT INTO users (name, email, password, is_admin) VALUES (?, ?, ?, 1)",
            ("Store Admin", "admin@shopkart.in", make_password("admin123")),
        )
    db.commit()
    db.close()


# ---------------------------------------------------------------------------
# 2. LOGIN HELPERS
# ---------------------------------------------------------------------------

def make_password(plain_text):
    """Return 'salt$hash' so that two users with the same password differ."""
    salt = token_hex(8)
    hashed = sha256((salt + plain_text).encode()).hexdigest()
    return salt + "$" + hashed


def check_password(plain_text, stored):
    salt, _, hashed = stored.partition("$")
    return sha256((salt + plain_text).encode()).hexdigest() == hashed


def current_user():
    """Return the logged-in user row, or None."""
    if "user_id" not in session:
        return None
    return run("SELECT * FROM users WHERE id = ?", (session["user_id"],), fetch="one")


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if current_user() is None:
            flash("Please sign in to continue.", "error")
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = current_user()
        if user is None or not user["is_admin"]:
            flash("Admin access only.", "error")
            return redirect(url_for("home"))
        return view(*args, **kwargs)
    return wrapped


# ---------------------------------------------------------------------------
# 3. CART HELPERS  (the cart is a dictionary kept inside the session)
# ---------------------------------------------------------------------------

def get_cart():
    """Return {product_id (str): quantity (int)}."""
    return session.get("cart", {})


def cart_items():
    """Join the session cart with the products table and compute the total."""
    cart = get_cart()
    items, total = [], 0.0
    for product_id, qty in cart.items():
        product = run("SELECT * FROM products WHERE id = ?", (product_id,), fetch="one")
        if product is None:
            continue
        line_total = round(product["price"] * qty, 2)
        total += line_total
        items.append({"product": product, "qty": qty, "line_total": line_total})
    return items, round(total, 2)


def save_cart(cart):
    session["cart"] = cart
    session.modified = True


@app.template_filter("money")
def money(value):
    """Format 2499.0 as 2,499.00"""
    return "{:,.2f}".format(float(value))


@app.context_processor
def inject_globals():
    return {
        "cart_count": sum(get_cart().values()),
        "current_user": current_user(),
        "year": datetime.now().year,
    }


# ---------------------------------------------------------------------------
# 4. PUBLIC PAGES
# ---------------------------------------------------------------------------

@app.route("/")
def home():
    search = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()

    sql = "SELECT * FROM products WHERE 1 = 1"
    args = []
    if search:
        sql += " AND (name LIKE ? OR description LIKE ?)"
        args += ["%" + search + "%", "%" + search + "%"]
    if category:
        sql += " AND category = ?"
        args.append(category)
    sql += " ORDER BY id"

    products = run(sql, args, fetch="all")
    categories = [row["category"] for row in run(
        "SELECT DISTINCT category FROM products ORDER BY category", fetch="all")]
    return render_template("index.html", products=products,
                           categories=categories, search=search, category=category)


@app.route("/product/<int:product_id>")
def product_detail(product_id):
    product = run("SELECT * FROM products WHERE id = ?", (product_id,), fetch="one")
    if product is None:
        flash("That product does not exist.", "error")
        return redirect(url_for("home"))
    related = run(
        "SELECT * FROM products WHERE category = ? AND id != ? LIMIT 3",
        (product["category"], product_id), fetch="all")
    return render_template("product.html", product=product, related=related)


@app.route("/search")
def search_redirect():
    return redirect(url_for("home", q=request.args.get("q", "")))


# ---------------------------------------------------------------------------
# 5. REGISTER / LOGIN / LOGOUT
# ---------------------------------------------------------------------------

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not name or not email or not password:
            flash("All fields are required.", "error")
        elif "@" not in email or "." not in email:
            flash("Please enter a valid email address.", "error")
        elif len(password) < 6:
            flash("Password must be at least 6 characters.", "error")
        elif run("SELECT id FROM users WHERE email = ?", (email,), fetch="one"):
            flash("An account with this email already exists.", "error")
        else:
            user_id = run(
                "INSERT INTO users (name, email, password) VALUES (?, ?, ?)",
                (name, email, make_password(password)))
            session["user_id"] = user_id
            flash("Welcome to ShopKart, " + name + "!", "success")
            return redirect(url_for("home"))

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = run("SELECT * FROM users WHERE email = ?", (email,), fetch="one")

        if user is None or not check_password(password, user["password"]):
            flash("Incorrect email or password.", "error")
        else:
            session["user_id"] = user["id"]
            flash("Signed in as " + user["name"] + ".", "success")
            next_page = request.args.get("next") or url_for("home")
            if not next_page.startswith("/"):
                next_page = url_for("home")
            return redirect(next_page)

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.pop("user_id", None)
    flash("You have been signed out.", "success")
    return redirect(url_for("home"))


# ---------------------------------------------------------------------------
# 6. CART
# ---------------------------------------------------------------------------

@app.route("/cart")
def cart():
    items, total = cart_items()
    return render_template("cart.html", items=items, total=total)


@app.route("/cart/add/<int:product_id>", methods=["POST"])
def cart_add(product_id):
    product = run("SELECT * FROM products WHERE id = ?", (product_id,), fetch="one")
    if product is None:
        flash("Product not found.", "error")
        return redirect(url_for("home"))

    qty = max(1, int(request.form.get("qty", 1)))
    cart = get_cart()
    key = str(product_id)
    new_qty = cart.get(key, 0) + qty
    if new_qty > product["stock"]:
        flash("Only " + str(product["stock"]) + " left in stock.", "error")
        new_qty = product["stock"]
    cart[key] = new_qty
    save_cart(cart)
    flash(product["name"] + " added to your cart.", "success")
    return redirect(request.form.get("back") or url_for("cart"))


@app.route("/cart/update", methods=["POST"])
def cart_update():
    cart = get_cart()
    for key in list(cart.keys()):
        value = request.form.get("qty_" + key)
        if value is None:
            continue
        qty = max(0, int(value))
        if qty == 0:
            cart.pop(key, None)
        else:
            cart[key] = qty
    save_cart(cart)
    flash("Cart updated.", "success")
    return redirect(url_for("cart"))


@app.route("/cart/remove/<int:product_id>", methods=["POST"])
def cart_remove(product_id):
    cart = get_cart()
    cart.pop(str(product_id), None)
    save_cart(cart)
    flash("Item removed.", "success")
    return redirect(url_for("cart"))


# ---------------------------------------------------------------------------
# 7. CHECKOUT AND ORDERS
# ---------------------------------------------------------------------------

@app.route("/checkout", methods=["GET", "POST"])
@login_required
def checkout():
    items, total = cart_items()
    if not items:
        flash("Your cart is empty.", "error")
        return redirect(url_for("home"))

    if request.method == "POST":
        address = request.form.get("address", "").strip()
        if len(address) < 10:
            flash("Please enter a full delivery address.", "error")
        else:
            # Two-step write: the order row first, then one row per item.
            order_id = run(
                "INSERT INTO orders (user_id, total, address, created_at) VALUES (?, ?, ?, ?)",
                (session["user_id"], total, address, datetime.now().strftime("%d %b %Y, %I:%M %p")))
            for item in items:
                product = item["product"]
                run("""INSERT INTO order_items (order_id, product_id, name, price, qty)
                       VALUES (?, ?, ?, ?, ?)""",
                    (order_id, product["id"], product["name"],
                     product["price"], item["qty"]))
                run("UPDATE products SET stock = stock - ? WHERE id = ?",
                    (item["qty"], product["id"]))
            save_cart({})
            flash("Order placed successfully. Thank you for shopping!", "success")
            return redirect(url_for("orders"))

    return render_template("checkout.html", items=items, total=total)


@app.route("/orders")
@login_required
def orders():
    rows = run("SELECT * FROM orders WHERE user_id = ? ORDER BY id DESC",
               (session["user_id"],), fetch="all")
    order_list = []
    for order in rows:
        items = run("SELECT * FROM order_items WHERE order_id = ?", (order["id"],), fetch="all")
        order_list.append({"order": order, "items": items})
    return render_template("orders.html", order_list=order_list)


# ---------------------------------------------------------------------------
# 8. ADMIN PANEL
# ---------------------------------------------------------------------------

@app.route("/admin")
@admin_required
def admin():
    products = run("SELECT * FROM products ORDER BY id", fetch="all")
    stats = {
        "products": run("SELECT COUNT(*) AS n FROM products", fetch="one")["n"],
        "orders": run("SELECT COUNT(*) AS n FROM orders", fetch="one")["n"],
        "users": run("SELECT COUNT(*) AS n FROM users", fetch="one")["n"],
        "revenue": run("SELECT IFNULL(SUM(total), 0) AS n FROM orders", fetch="one")["n"],
    }
    return render_template("admin.html", products=products, stats=stats)


@app.route("/admin/product/add", methods=["POST"])
@admin_required
def admin_add():
    name = request.form.get("name", "").strip()
    category = request.form.get("category", "").strip() or "Other"
    description = request.form.get("description", "").strip()
    emoji = request.form.get("emoji", "").strip() or "📦"
    try:
        price = float(request.form.get("price", 0))
        stock = int(request.form.get("stock", 0))
    except ValueError:
        flash("Price must be a number and stock a whole number.", "error")
        return redirect(url_for("admin"))

    if not name or price <= 0:
        flash("Product name and a positive price are required.", "error")
    else:
        run("""INSERT INTO products (name, description, category, price, stock, emoji)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (name, description, category, price, stock, emoji))
        flash(name + " added to the catalogue.", "success")
    return redirect(url_for("admin"))


@app.route("/admin/product/<int:product_id>/edit", methods=["GET", "POST"])
@admin_required
def admin_edit(product_id):
    product = run("SELECT * FROM products WHERE id = ?", (product_id,), fetch="one")
    if product is None:
        flash("Product not found.", "error")
        return redirect(url_for("admin"))

    if request.method == "POST":
        try:
            price = float(request.form.get("price", 0))
            stock = int(request.form.get("stock", 0))
        except ValueError:
            flash("Price must be a number and stock a whole number.", "error")
            return redirect(url_for("admin_edit", product_id=product_id))

        run("""UPDATE products SET name = ?, description = ?, category = ?,
                      price = ?, stock = ?, emoji = ? WHERE id = ?""",
            (request.form.get("name", "").strip(),
             request.form.get("description", "").strip(),
             request.form.get("category", "").strip() or "Other",
             price, stock,
             request.form.get("emoji", "").strip() or "📦",
             product_id))
        flash("Product updated.", "success")
        return redirect(url_for("admin"))

    return render_template("admin_edit.html", product=product)


@app.route("/admin/product/<int:product_id>/delete", methods=["POST"])
@admin_required
def admin_delete(product_id):
    run("DELETE FROM products WHERE id = ?", (product_id,))
    flash("Product deleted.", "success")
    return redirect(url_for("admin"))


@app.route("/admin/orders")
@admin_required
def admin_orders():
    rows = run("""SELECT orders.*, users.name AS customer, users.email
                  FROM orders JOIN users ON users.id = orders.user_id
                  ORDER BY orders.id DESC""", fetch="all")
    order_list = []
    for order in rows:
        items = run("SELECT * FROM order_items WHERE order_id = ?", (order["id"],), fetch="all")
        order_list.append({"order": order, "items": items})
    return render_template("admin_orders.html", order_list=order_list)


# ---------------------------------------------------------------------------
# 9. START THE PROGRAM
# ---------------------------------------------------------------------------

# Build the database and sample data as soon as the file is loaded. This works
# both when app.py is run directly and when a web server imports it (for example
# on PythonAnywhere). init_db() is safe to call again: it only creates missing
# tables and only inserts sample data into an empty catalogue.
init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=3000, debug=True)
