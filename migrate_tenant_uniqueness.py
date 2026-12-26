
import sqlite3
from business_db import DB_NAME

conn = sqlite3.connect(DB_NAME)
conn.row_factory = sqlite3.Row

try:
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.execute("BEGIN IMMEDIATE")

    # PRODUCTS: remove global SKU uniqueness
    conn.execute("""
        CREATE TABLE products_new (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            sku TEXT,
            category TEXT,
            purchase_price REAL NOT NULL DEFAULT 0,
            selling_price REAL NOT NULL DEFAULT 0,
            stock_quantity REAL NOT NULL DEFAULT 0,
            low_stock_limit REAL NOT NULL DEFAULT 5,
            unit TEXT NOT NULL DEFAULT 'pcs',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            business_id INTEGER REFERENCES businesses(id),
            UNIQUE (business_id, sku)
        )
    """)

    conn.execute("""
        INSERT INTO products_new
        SELECT id, name, sku, category, purchase_price,
               selling_price, stock_quantity, low_stock_limit,
               unit, created_at, business_id
        FROM products
    """)

    conn.execute("DROP TABLE products")
    conn.execute("ALTER TABLE products_new RENAME TO products")

    conn.execute("""
        CREATE INDEX idx_products_business_id
        ON products(business_id)
    """)

    # SALES: remove global invoice uniqueness
    conn.execute("""
        CREATE TABLE sales_new (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            invoice_number TEXT,
            total_amount REAL NOT NULL DEFAULT 0,
            total_cost REAL NOT NULL DEFAULT 0,
            sale_date TEXT DEFAULT CURRENT_TIMESTAMP,
            business_id INTEGER REFERENCES businesses(id),
            UNIQUE (business_id, invoice_number)
        )
    """)

    conn.execute("""
        INSERT INTO sales_new
        SELECT id, invoice_number, total_amount,
               total_cost, sale_date, business_id
        FROM sales
    """)

    conn.execute("DROP TABLE sales")
    conn.execute("ALTER TABLE sales_new RENAME TO sales")

    conn.execute("""
        CREATE INDEX idx_sales_business_id
        ON sales(business_id)
    """)

    # Check foreign keys before committing
    violations = conn.execute(
        "PRAGMA foreign_key_check"
    ).fetchall()

    if violations:
        raise Exception(
            f"Foreign key violations: {[tuple(v) for v in violations]}"
        )

    conn.commit()
    print("SUCCESS: Multi-tenant uniqueness migration completed!")

except Exception as e:
    conn.rollback()
    print("MIGRATION FAILED:", e)

finally:
    conn.execute("PRAGMA foreign_keys = ON")
    conn.close()
