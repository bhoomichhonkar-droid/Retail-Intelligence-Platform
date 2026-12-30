
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from typing import List
from datetime import datetime

from business_db import get_connection
from auth import get_current_user

router = APIRouter(
    prefix="/sales",
    tags=["Sales Management"]
)


class SaleItemRequest(BaseModel):
    product_id: int
    quantity: float = Field(gt=0)


class SaleRequest(BaseModel):
    items: List[SaleItemRequest] = Field(min_length=1)


class POSItemRequest(BaseModel):
    sku: str = Field(min_length=1, max_length=100)
    quantity: float = Field(gt=0)


class POSSyncRequest(BaseModel):
    external_invoice_id: str = Field(min_length=1, max_length=120)
    items: List[POSItemRequest] = Field(min_length=1)



# 1. Create a new sale
@router.post("/")
def create_sale(
    request: SaleRequest,
    current_user: dict = Depends(get_current_user)
):
    business_id = current_user["business_id"]
    conn = get_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        product_ids = [item.product_id for item in request.items]

        if len(product_ids) != len(set(product_ids)):
            raise HTTPException(
                status_code=400,
                detail="Same product cannot be added twice. Combine its quantity."
            )

        total_amount = 0
        total_cost = 0
        sale_items = []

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

            if product["stock_quantity"] < item.quantity:
                raise HTTPException(
                    status_code=400,
                    detail=f"Insufficient stock for {product['name']}. Available: {product['stock_quantity']}"
                )

            selling_price = product["selling_price"]
            cost_price = product["purchase_price"]

            subtotal = selling_price * item.quantity
            cost = cost_price * item.quantity

            total_amount += subtotal
            total_cost += cost

            sale_items.append({
                "product_id": item.product_id,
                "quantity": item.quantity,
                "selling_price": selling_price,
                "cost_price": cost_price,
                "subtotal": subtotal
            })

        invoice_number = "INV-" + datetime.now().strftime(
            "%Y%m%d%H%M%S%f"
        )

        cursor = conn.execute(
            """
            INSERT INTO sales (
                business_id,
                invoice_number,
                total_amount,
                total_cost
            )
            VALUES (?, ?, ?, ?)
            """,
            (business_id, invoice_number, total_amount, total_cost)
        )

        sale_id = cursor.lastrowid

        for item in sale_items:
            conn.execute(
                """
                INSERT INTO sale_items (
                    sale_id,
                    product_id,
                    quantity,
                    selling_price,
                    cost_price,
                    subtotal
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    sale_id,
                    item["product_id"],
                    item["quantity"],
                    item["selling_price"],
                    item["cost_price"],
                    item["subtotal"]
                )
            )

            conn.execute(
                """
                UPDATE products
                SET stock_quantity = stock_quantity - ?
                WHERE id = ? AND business_id = ?
                """,
                (item["quantity"], item["product_id"], business_id)
            )

        conn.commit()

        return {
            "message": "Sale created successfully!",
            "sale_id": sale_id,
            "invoice_number": invoice_number,
            "total_amount": round(total_amount, 2),
            "total_cost": round(total_cost, 2),
            "profit": round(total_amount - total_cost, 2),
            "items": sale_items
        }

    except HTTPException:
        conn.rollback()
        raise

    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=str(e))

    finally:
        conn.close()

# POS INTEGRATION
@router.post("/pos-sync")
def sync_pos_sale(
    request: POSSyncRequest,
    current_user: dict = Depends(get_current_user)
):
    business_id = current_user["business_id"]
    conn = get_connection()

    invoice_number = (
        f"POS-{business_id}-{request.external_invoice_id.strip()}"
    )

    try:
        conn.execute("BEGIN IMMEDIATE")

        existing = conn.execute(
            """
            SELECT id FROM sales
            WHERE invoice_number = ? AND business_id = ?
            """,
            (invoice_number, business_id)
        ).fetchone()

        if existing:
            raise HTTPException(
                status_code=409,
                detail="This POS invoice has already been synced."
            )

        normalized_skus = [
            item.sku.strip().upper()
            for item in request.items
        ]

        if len(normalized_skus) != len(set(normalized_skus)):
            raise HTTPException(
                status_code=400,
                detail="Duplicate SKUs found. Combine their quantities."
            )

        total_amount = 0
        total_cost = 0
        sale_items = []

        for item in request.items:
            product = conn.execute(
                """
                SELECT * FROM products
                WHERE UPPER(sku) = ? AND business_id = ?
                """,
                (item.sku.strip().upper(), business_id)
            ).fetchone()

            if product is None:
                raise HTTPException(
                    status_code=404,
                    detail=f"SKU not found: {item.sku}"
                )

            if product["stock_quantity"] < item.quantity:
                raise HTTPException(
                    status_code=400,
                    detail=f"Insufficient stock for {product['name']}"
                )

            selling_price = product["selling_price"]
            cost_price = product["purchase_price"]
            subtotal = selling_price * item.quantity

            total_amount += subtotal
            total_cost += cost_price * item.quantity

            sale_items.append({
                "product_id": product["id"],
                "sku": product["sku"],
                "product_name": product["name"],
                "quantity": item.quantity,
                "selling_price": selling_price,
                "cost_price": cost_price,
                "subtotal": subtotal
            })

        cursor = conn.execute(
            """
            INSERT INTO sales (
                business_id,
                invoice_number,
                total_amount,
                total_cost
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                business_id,
                invoice_number,
                total_amount,
                total_cost
            )
        )

        sale_id = cursor.lastrowid

        for item in sale_items:
            conn.execute(
                """
                INSERT INTO sale_items (
                    sale_id,
                    product_id,
                    quantity,
                    selling_price,
                    cost_price,
                    subtotal
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    sale_id,
                    item["product_id"],
                    item["quantity"],
                    item["selling_price"],
                    item["cost_price"],
                    item["subtotal"]
                )
            )

            conn.execute(
                """
                UPDATE products
                SET stock_quantity = stock_quantity - ?
                WHERE id = ? AND business_id = ?
                """,
                (item["quantity"], item["product_id"], business_id)
            )

        conn.commit()

        return {
            "message": "POS sale synced successfully",
            "sale_id": sale_id,
            "external_invoice_id": request.external_invoice_id,
            "invoice_number": invoice_number,
            "total_amount": round(total_amount, 2),
            "total_cost": round(total_cost, 2),
            "profit": round(total_amount - total_cost, 2),
            "items": sale_items
        }

    except HTTPException:
        conn.rollback()
        raise

    except Exception:
        conn.rollback()
        raise HTTPException(
            status_code=500,
            detail="POS synchronization failed."
        )

    finally:
        conn.close()


# 2. Get all sales
@router.get("/")
def get_sales(
    current_user: dict = Depends(get_current_user)
):
    conn = get_connection()

    try:
        rows = conn.execute(
            """
            SELECT *
            FROM sales
            WHERE business_id = ?
            ORDER BY id DESC
            """,
            (current_user["business_id"],)
        ).fetchall()

        return [dict(row) for row in rows]

    finally:
        conn.close()


# 3. Sales summary
@router.get("/summary")
def sales_summary(
    current_user: dict = Depends(get_current_user)
):
    conn = get_connection()

    try:
        result = conn.execute(
            """
            SELECT
                COUNT(*) AS total_sales,
                COALESCE(SUM(total_amount), 0) AS total_revenue,
                COALESCE(SUM(total_cost), 0) AS total_cost
            FROM sales
            WHERE business_id = ?
            """,
            (current_user["business_id"],)
        ).fetchone()

        revenue = result["total_revenue"]
        cost = result["total_cost"]

        return {
            "total_sales": result["total_sales"],
            "total_revenue": round(revenue, 2),
            "total_cost": round(cost, 2),
            "total_profit": round(revenue - cost, 2)
        }

    finally:
        conn.close()


# 4. Get individual sale details
@router.get("/{sale_id}")
def get_sale(
    sale_id: int,
    current_user: dict = Depends(get_current_user)
):
    conn = get_connection()

    try:
        sale = conn.execute(
            """
            SELECT *
            FROM sales
            WHERE id = ? AND business_id = ?
            """,
            (sale_id, current_user["business_id"])
        ).fetchone()

        if sale is None:
            raise HTTPException(
                status_code=404,
                detail="Sale not found"
            )

        items = conn.execute(
            """
            SELECT
                si.*,
                p.name AS product_name,
                p.sku
            FROM sale_items si
            JOIN products p ON si.product_id = p.id
            WHERE si.sale_id = ?
            """,
            (sale_id,)
        ).fetchall()

        return {
            "sale": dict(sale),
            "items": [dict(item) for item in items]
        }

    finally:
        conn.close()
