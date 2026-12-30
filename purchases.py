
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from typing import List, Optional

from business_db import get_connection
from auth import get_current_user

router = APIRouter(
    prefix="/purchases",
    tags=["Purchase & Supplier Management"]
)


# REQUEST MODELS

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


# 1. ADD SUPPLIER


@router.post("/suppliers/")
def add_supplier(
    request: SupplierRequest,
    current_user: dict = Depends(get_current_user)
):
    business_id = current_user["business_id"]
    conn = get_connection()

    try:
        name = request.name.strip()

        if not name:
            raise HTTPException(
                status_code=400,
                detail="Supplier name cannot be empty"
            )

        existing = conn.execute(
            """
            SELECT id FROM suppliers
            WHERE business_id = ?
            AND LOWER(TRIM(name)) = LOWER(?)
            """,
            (business_id, name)
        ).fetchone()

        if existing:
            raise HTTPException(
                status_code=409,
                detail="This supplier already exists for this business."
            )

        cursor = conn.execute(
            """
            INSERT INTO suppliers (business_id, name, phone, email)
            VALUES (?, ?, ?, ?)
            """,
            (business_id, name, request.phone, request.email)
        )

        conn.commit()

        return {
            "message": "Supplier added successfully!",
            "supplier_id": cursor.lastrowid,
            "name": name
        }

    except HTTPException:
        conn.rollback()
        raise

    finally:
        conn.close()


# 2. GET ALL SUPPLIERS

@router.get("/suppliers/")
def get_suppliers(
    current_user: dict = Depends(get_current_user)
):
    conn = get_connection()

    try:
        rows = conn.execute(
            """
            SELECT *
            FROM suppliers
            WHERE business_id = ?
            ORDER BY id DESC
            """,
            (current_user["business_id"],)
        ).fetchall()

        return [dict(row) for row in rows]

    finally:
        conn.close()


# 3. CREATE PURCHASE


# 3. CREATE PURCHASE

@router.post("/")
def create_purchase(
    request: PurchaseRequest,
    current_user: dict = Depends(get_current_user)
):
    business_id = current_user["business_id"]
    conn = get_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        invoice_number = (
            request.invoice_number.strip()
            if request.invoice_number and request.invoice_number.strip()
            else None
        )

        if invoice_number:
            existing_invoice = conn.execute(
                """
                SELECT id FROM purchases
                WHERE business_id = ?
                AND LOWER(TRIM(invoice_number)) = LOWER(?)
                """,
                (business_id, invoice_number)
            ).fetchone()

            if existing_invoice:
                raise HTTPException(
                    status_code=409,
                    detail="This invoice number already exists for this business."
                )

        if request.supplier_id is not None:
            supplier = conn.execute(
                """
                SELECT id FROM suppliers
                WHERE id = ? AND business_id = ?
                """,
                (request.supplier_id, business_id)
            ).fetchone()

            if supplier is None:
                raise HTTPException(status_code=404, detail="Supplier not found")

        product_ids = [item.product_id for item in request.items]

        if len(product_ids) != len(set(product_ids)):
            raise HTTPException(
                status_code=400,
                detail="Duplicate products not allowed. Combine quantities."
            )

        total_amount = 0
        purchase_items = []

        for item in request.items:
            product = conn.execute(
                """
                SELECT * FROM products
                WHERE id = ? AND business_id = ?
                """,
                (item.product_id, business_id)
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
                business_id,
                supplier_id,
                invoice_number,
                total_amount
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                business_id,
                request.supplier_id,
                invoice_number,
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
                    subtotal,
                    business_id
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    purchase_id,
                    item["product_id"],
                    item["quantity"],
                    item["purchase_price"],
                    item["subtotal"],
                    business_id
                )
            )

            conn.execute(
                """
                UPDATE products
                SET stock_quantity = stock_quantity + ?
                WHERE id = ? AND business_id = ?
                """,
                (item["quantity"], item["product_id"], business_id)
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
        raise HTTPException(status_code=500, detail=str(e))

    finally:
        conn.close()

# 4. GET ALL PURCHASES

@router.get("/")
def get_purchases(
    current_user: dict = Depends(get_current_user)
):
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
                AND s.business_id = p.business_id
            WHERE p.business_id = ?
            ORDER BY p.id DESC
            """,
            (current_user["business_id"],)
        ).fetchall()

        return [dict(row) for row in rows]

    finally:
        conn.close()


# 5. GET PURCHASE DETAILS

@router.get("/{purchase_id}")
def get_purchase(
    purchase_id: int,
    current_user: dict = Depends(get_current_user)
):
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
                AND s.business_id = p.business_id
            WHERE p.id = ? AND p.business_id = ?
            """,
            (purchase_id, current_user["business_id"])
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
              AND pr.business_id = ?
            """,
            (purchase_id, current_user["business_id"])
        ).fetchall()

        return {
            "purchase": dict(purchase),
            "items": [dict(item) for item in items]
        }

    finally:
        conn.close()
