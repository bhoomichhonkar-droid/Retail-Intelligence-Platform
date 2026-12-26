
from business_db import get_connection


def migrate_items():

    conn = get_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        migrations = [
            ("sale_items", "sale_id", "sales"),
            ("purchase_items", "purchase_id", "purchases")
        ]

        for table, parent_id, parent_table in migrations:

            columns = [
                row["name"]
                for row in conn.execute(
                    f"PRAGMA table_info({table})"
                ).fetchall()
            ]

            if "business_id" not in columns:
                conn.execute(
                    f"""
                    ALTER TABLE {table}
                    ADD COLUMN business_id INTEGER
                    REFERENCES businesses(id)
                    """
                )

                print(f"Added business_id to {table}")

            # Assign business ID from parent transaction
            conn.execute(
                f"""
                UPDATE {table}
                SET business_id = (
                    SELECT business_id
                    FROM {parent_table}
                    WHERE {parent_table}.id = {table}.{parent_id}
                )
                WHERE business_id IS NULL
                """
            )

            # Verify all records have a business
            result = conn.execute(
                f"""
                SELECT COUNT(*) AS missing
                FROM {table}
                WHERE business_id IS NULL
                """
            ).fetchone()

            if result["missing"] > 0:
                raise Exception(
                    f"{table} has {result['missing']} "
                    "records without business_id"
                )

            conn.execute(
                f"""
                CREATE INDEX IF NOT EXISTS
                idx_{table}_business_id
                ON {table}(business_id)
                """
            )

            print(f"{table}: Business assignment verified")

        conn.commit()

        print("\nTRANSACTION ITEMS MIGRATION SUCCESSFUL!")

    except Exception as e:
        conn.rollback()
        print("MIGRATION FAILED:", e)
        raise

    finally:
        conn.close()


if __name__ == "__main__":
    migrate_items()
