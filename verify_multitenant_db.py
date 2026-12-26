
from business_db import get_connection

conn = get_connection()

try:
    print("\n========== BUSINESS DATA ==========")

    for row in conn.execute(
        "SELECT * FROM businesses"
    ).fetchall():
        print(dict(row))

    tables = [
        "products",
        "suppliers",
        "sales",
        "sale_items",
        "purchases",
        "purchase_items",
        "expenses"
    ]

    print("\n========== BUSINESS ID CHECK ==========")

    for table in tables:
        result = conn.execute(
            f"""
            SELECT
                COUNT(*) AS total,
                COUNT(business_id) AS assigned,
                COUNT(DISTINCT business_id) AS businesses
            FROM {table}
            """
        ).fetchone()

        print(table, dict(result))

    print("\n========== UNIQUE INDEXES ==========")

    for table in ["products", "sales", "purchases"]:
        print(f"\n{table}:")

        indexes = conn.execute(
            f"PRAGMA index_list({table})"
        ).fetchall()

        for index in indexes:
            index_name = index["name"]

            details = conn.execute(
                f'PRAGMA index_info("{index_name}")'
            ).fetchall()

            print({
                "index": index_name,
                "unique": index["unique"],
                "columns": [item["name"] for item in details]
            })

    print("\n========== FOREIGN KEY CHECK ==========")

    errors = conn.execute(
        "PRAGMA foreign_key_check"
    ).fetchall()

    if errors:
        for error in errors:
            print(dict(error))
    else:
        print("No foreign key violations found.")

    print("\n========== CROSS-BUSINESS CHECK ==========")

    checks = [
        """
        SELECT COUNT(*) FROM sale_items si
        JOIN sales s ON si.sale_id = s.id
        JOIN products p ON si.product_id = p.id
        WHERE si.business_id != s.business_id
           OR si.business_id != p.business_id
        """,
        """
        SELECT COUNT(*) FROM purchase_items pi
        JOIN purchases pu ON pi.purchase_id = pu.id
        JOIN products p ON pi.product_id = p.id
        WHERE pi.business_id != pu.business_id
           OR pi.business_id != p.business_id
        """
    ]

    for query in checks:
        print("Mismatches:", conn.execute(query).fetchone()[0])

finally:
    conn.close()

print("\nDATABASE VERIFICATION COMPLETED")
