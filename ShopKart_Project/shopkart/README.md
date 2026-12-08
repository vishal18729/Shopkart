# ShopKart — an e-commerce website in Python

A complete online store written **only in Python** (plus normal HTML/CSS pages).
No JavaScript, no paid services, one database file. Built as a CBSE Class 12
Computer Science project, so every line is something you can explain in a viva.

---

## 1. How to run it

```bash
pip install -r requirements.txt
python app.py
```

Then open **http://127.0.0.1:3000** in a browser.

The first run creates `shop.db` automatically and fills it with 10 sample
products. Delete `shop.db` if you ever want a fresh start.

### Login details

| Role     | Email               | Password  |
|----------|---------------------|-----------|
| Admin    | `admin@shopkart.in` | `admin123` |
| Customer | register your own   | your choice |

---

## 2. What the site can do

**Customer side**
- Browse the catalogue, filter by category, search by name
- Product detail page with stock count and quantity picker
- Register / sign in / sign out (passwords are stored hashed, never in plain text)
- Cart: add items, change quantity, remove items (kept in the session)
- Checkout with a delivery address → creates a real order in the database,
  reduces the stock, and shows up under **My orders**

**Admin side** (sign in as the admin account)
- Dashboard with totals: products, orders, customers, revenue
- Add a product, edit a product, delete a product
- See every order placed by every customer

Business rules implemented in Python: free delivery above ₹999 (otherwise ₹49),
stock is checked before an item enters the cart, and stock is reduced when an
order is placed.

---

## 3. Files in the project

```
shopkart/
├── app.py               ← all the Python: routes, database, login, cart, admin
├── requirements.txt
├── shop.db              ← created automatically on the first run
├── static/
│   └── style.css        ← the only styling file
└── templates/
    ├── base.html        ← header, search bar, menu, footer
    ├── index.html       ← home page + product grid
    ├── product.html     ← single product
    ├── cart.html        ← cart page
    ├── checkout.html    ← address form + place order
    ├── login.html
    ├── register.html
    ├── orders.html      ← customer's order history
    ├── admin.html       ← dashboard + add product
    ├── admin_edit.html
    └── admin_orders.html
```

---

## 4. Database design (4 tables)

```
users(id, name, email, password, is_admin)
products(id, name, description, category, price, stock, emoji)
orders(id, user_id, total, address, created_at)
order_items(id, order_id, product_id, name, price, qty)
```

`orders.user_id` points to `users.id` and `order_items.order_id` points to
`orders.id` — the two **foreign keys** show the one-to-many relationship between
a customer and their orders, and between an order and its items.

SQL used in `app.py`:

| Operation | Example in the code |
|-----------|---------------------|
| Create tables | `CREATE TABLE IF NOT EXISTS products (...)` |
| Insert | `INSERT INTO products (name, price) VALUES (?, ?)` |
| Select | `SELECT * FROM products WHERE category = ?` |
| Select + join | `SELECT orders.*, users.name FROM orders JOIN users ON users.id = orders.user_id` |
| Update | `UPDATE products SET stock = stock - ? WHERE id = ?` |
| Delete | `DELETE FROM products WHERE id = ?` |
| Aggregate | `SELECT COUNT(*), SUM(total) FROM orders` |

Parameterised queries (`?` placeholders) are used everywhere, which is what
keeps the site safe from SQL injection.

---

## 5. Which part of the Class 12 syllabus it covers

| Syllabus topic | Where it appears |
|---|---|
| Python revision — functions, lists, dictionaries, strings | `cart_items()`, `get_cart()`, `money()` filter |
| Data structures — dictionary, list of dictionaries | the cart, the order summary |
| Functions with default arguments | `run(sql, args=(), fetch=None)` |
| Modules | `os`, `sqlite3`, `datetime`, `hashlib`, `secrets` |
| SQL — DDL, DML, aggregate functions, joins | `init_db()` and every query in `app.py` |
| Database connectivity | `sqlite3.connect(...)`, `cursor.execute(...)`, `commit()` |
| Interface / front-end | `templates/*.html` filled in by Jinja loops and conditions |

### Note on MySQL
CBSE usually teaches **MySQL** with `mysql.connector`. SQLite is used here
because it needs no server and no installation at all, and the SQL is almost
identical. To use MySQL instead, replace the connection part:

```python
import mysql.connector

def get_db():
    return mysql.connector.connect(
        host="localhost", user="root", password="yourpassword", database="shopkart")

# and in SQL use %s instead of ? :
cursor.execute("SELECT * FROM products WHERE category = %s", (category,))
```

In MySQL, write `id INT PRIMARY KEY AUTO_INCREMENT` and
`price DECIMAL(10,2)` in `CREATE TABLE`.

---

## 6. Ideas for extending it (for the report / viva)

1. Product ratings and reviews (one more table).
2. A wishlist stored per user.
3. Coupon codes with a percentage discount.
4. Email confirmation after checkout.
5. Sales chart on the admin dashboard.
