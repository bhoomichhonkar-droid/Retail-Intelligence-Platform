
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import List, Optional

from business_db import get_connection

router = APIRouter(
    prefix="/purchases",
    tags=["Purchase & Supplier Management"]
)


# -------------------------
# REQUEST MODELS
# -------------------------

class SupplierRequest(BaseModel):
    name: str
    phone: Optional[str] = None
    email: Optional[str] = None


class PurchaseItemRequest(BaseModel):
    product_id: int
    quantity: float = Field(gt=0)
    purchase_price: float = Field(ge=0)


class PurchaseRequest(BaseModel):
    supplier_id: Optional[int] = None
    invoice_number: Optional[str] = None
    items: List[PurchaseItemRequest] = Field(min_length=1)


# -------------------------
# 1. ADD SUPPLIER
# -------------------------

@router.post("/suppliers/")
def add_supplier(request: SupplierRequest):

    conn = get_connection()

    try:
        name = request.name.strip()

        if not name:
            raise HTTPException(
                status_code=400,
                detail="Supplier name cannot be empty"
            )

        cursor = conn.execute(
            """
            INSERT INTO suppliers (name, phone, email)
            VALUES (?, ?, ?)
            """,
            (name, request.phone, request.email)
        )

        conn.commit()

        return {
            "message": "Supplier added successfully!",
            "supplier_id": cursor.lastrowid,
            "name": name
        }

    finally:
        conn.close()


# -------------------------
# 2. GET ALL SUPPLIERS
# -------------------------

@router.get("/suppliers/")
def get_suppliers():

    conn = get_connection()

    try:
        rows = conn.execute(
            """
            SELECT * FROM suppliers
            ORDER BY id DESC
            """
        ).fetchall()

        return [dict(row) for row in rows]

    finally:
        conn.close()


# -------------------------
# 3. CREATE PURCHASE
# -------------------------

@router.post("/")
def create_purchase(request: PurchaseRequest):

    conn = get_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        if request.supplier_id is not None:

            supplier = conn.execute(
                "SELECT id FROM suppliers WHERE id = ?",
                (request.supplier_id,)
            ).fetchone()

            if supplier is None:
                raise HTTPException(
                    status_code=404,
                    detail="Supplier not found"
                )

        product_ids = [
            item.product_id for item in request.items
        ]

        if len(product_ids) != len(set(product_ids)):
            raise HTTPException(
                status_code=400,
                detail="Duplicate products not allowed. Combine quantities."
            )

        total_amount = 0
        purchase_items = []

        for item in request.items:

            product = conn.execute(
                "SELECT * FROM products WHERE id = ?",
                (item.product_id,)
            ).fetchone()

            if product is None:
                raise HTTPException(
                    status_code=404,
                    detail=f"Product ID {item.product_id} not found"
                )

            subtotal = item.quantity * item.purchase_price

            total_amount += subtotal

            purchase_items.append({
                "product_id": item.product_id,
                "quantity": item.quantity,
                "purchase_price": item.purchase_price,
                "subtotal": subtotal
            })

        cursor = conn.execute(
            """
            INSERT INTO purchases (
                supplier_id,
                invoice_number,
                total_amount
            )
            VALUES (?, ?, ?)
            """,
            (
                request.supplier_id,
                request.invoice_number,
                total_amount
            )
        )

        purchase_id = cursor.lastrowid

        for item in purchase_items:

            conn.execute(
                """
                INSERT INTO purchase_items (
                    purchase_id,
                    product_id,
                    quantity,
                    purchase_price,
                    subtotal
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    purchase_id,
                    item["product_id"],
                    item["quantity"],
                    item["purchase_price"],
                    item["subtotal"]
                )
            )

            # Increase product stock
            conn.execute(
                """
                UPDATE products
                SET stock_quantity = stock_quantity + ?
                WHERE id = ?
                """,
                (item["quantity"], item["product_id"])
            )

        conn.commit()

        return {
            "message": "Purchase created successfully!",
            "purchase_id": purchase_id,
            "total_amount": round(total_amount, 2),
            "items": purchase_items
        }

    except HTTPException:
        conn.rollback()
        raise

    except Exception as e:
        conn.rollback()
        raise HTTPException(
            status_code=500,
            detail=str(e)
        )

    finally:
        conn.close()


# -------------------------
# 4. GET ALL PURCHASES
# -------------------------

@router.get("/")
def get_purchases():

    conn = get_connection()

    try:
        rows = conn.execute(
            """
            SELECT
                p.*,
                s.name AS supplier_name
            FROM purchases p
            LEFT JOIN suppliers s
                ON p.supplier_id = s.id
            ORDER BY p.id DESC
            """
        ).fetchall()

        return [dict(row) for row in rows]

    finally:
        conn.close()


# -------------------------
# 5. GET PURCHASE DETAILS
# -------------------------

@router.get("/{purchase_id}")
def get_purchase(purchase_id: int):

    conn = get_connection()

    try:
        purchase = conn.execute(
            """
            SELECT
                p.*,
                s.name AS supplier_name
            FROM purchases p
            LEFT JOIN suppliers s
                ON p.supplier_id = s.id
            WHERE p.id = ?
            """,
            (purchase_id,)
        ).fetchone()

        if purchase is None:
            raise HTTPException(
                status_code=404,
                detail="Purchase not found"
            )

        items = conn.execute(
            """
            SELECT
                pi.*,
                pr.name AS product_name,
                pr.sku
            FROM purchase_items pi
            JOIN products pr
                ON pi.product_id = pr.id
            WHERE pi.purchase_id = ?
            """,
            (purchase_id,)
        ).fetchall()

        return {
            "purchase": dict(purchase),
            "items": [dict(item) for item in items]
        }

    finally:
        conn.close()
