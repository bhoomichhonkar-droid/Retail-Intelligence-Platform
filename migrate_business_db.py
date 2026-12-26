
import sqlite3
from business_db import get_connection

TABLES = [
    "products",
    "suppliers",
    "sales",
    "purchases",
    "expenses"
]


def migrate_database():

    conn = get_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        # Verify existing business
        business = conn.execute(
            "SELECT id FROM businesses WHERE id = 1"
        ).fetchone()

        if business is None:
            raise Exception("Existing Business ID 1 not found!")

        for table in TABLES:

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

            else:
                print(f"business_id already exists in {table}")

            # Assign existing records to Business ID 1
            conn.execute(
                f"""
                UPDATE {table}
                SET business_id = 1
                WHERE business_id IS NULL
                """
            )

            # Create business-wise lookup index
            conn.execute(
                f"""
                CREATE INDEX IF NOT EXISTS
                idx_{table}_business_id
                ON {table}(business_id)
                """
            )

        conn.commit()

        print("\nMIGRATION SUCCESSFUL!")

        print("\nVERIFYING EXISTING DATA:")

        for table in TABLES:

            result = conn.execute(
                f"""
                SELECT
                    COUNT(*) AS total,
                    COUNT(business_id) AS assigned
                FROM {table}
                """
            ).fetchone()

            print(
                f"{table}: "
                f"Total={result['total']}, "
                f"Assigned={result['assigned']}"
            )

    except Exception as e:

        conn.rollback()
        print("\nMIGRATION FAILED!")
        print("Error:", e)
        raise

    finally:
        conn.close()


if __name__ == "__main__":
    migrate_database()
