print("NEW CHECK FILE RUNNING")

from business_db import get_connection, DB_NAME

print("DATABASE PATH:", DB_NAME)

conn = get_connection()

print("DATABASE FILE:", conn.execute("PRAGMA database_list").fetchall())

conn.executescript("""
CREATE TABLE IF NOT EXISTS businesses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    business_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    email TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL,
    FOREIGN KEY (business_id) REFERENCES businesses(id),
    UNIQUE (business_id, email)
);
""")

conn.commit()

tables = conn.execute("""
SELECT name FROM sqlite_master
WHERE type='table'
ORDER BY name
""").fetchall()

print("FINAL DATABASE TABLES:")
for table in tables:
    print("-", table["name"])

conn.close()