print("INSPECT FILE STARTED")

from business_db import get_connection, DB_NAME

print("DATABASE PATH:", DB_NAME)

conn = get_connection()

print("\nBUSINESSES:")
for row in conn.execute("SELECT * FROM businesses").fetchall():
    print(dict(row))

print("\nUSERS:")
for row in conn.execute(
    "SELECT id, business_id, name, email, role FROM users"
).fetchall():
    print(dict(row))

print("\nTABLE COUNTS:")

tables = [
    "products",
    "suppliers",
    "sales",
    "sale_items",
    "purchases",
    "purchase_items",
    "expenses"
]

for table in tables:
    count = conn.execute(
        f"SELECT COUNT(*) FROM {table}"
    ).fetchone()[0]

    print(table, ":", count)

conn.close()

print("\nINSPECTION COMPLETED")