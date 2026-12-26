
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import List
from datetime import datetime

from business_db import get_connection

router = APIRouter(
    prefix="/sales",
    tags=["Sales Management"]
)


# Request models
class SaleItemRequest(BaseModel):
    product_id: int
    quantity: float = Field(gt=0)


class SaleRequest(BaseModel):
    items: List[SaleItemRequest] = Field(min_length=1)


# 1. Create a new sale
@router.post("/")
def create_sale(request: SaleRequest):

    conn = get_connection()

    try:
        # Start transaction
        conn.execute("BEGIN IMMEDIATE")

        # Prevent duplicate products in one request
        product_ids = [item.product_id for item in request.items]

        if len(product_ids) != len(set(product_ids)):
            raise HTTPException(
                status_code=400,
                detail="Same product cannot be added twice. Combine its quantity."
            )

        total_amount = 0
        total_cost = 0
        sale_items = []

        # Validate products and calculate bill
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

        # Generate invoice number
        invoice_number = "INV-" + datetime.now().strftime(
            "%Y%m%d%H%M%S%f"
        )

        # Save sale
        cursor = conn.execute(
            """
            INSERT INTO sales (
                invoice_number,
                total_amount,
                total_cost
            )
            VALUES (?, ?, ?)
            """,
            (invoice_number, total_amount, total_cost)
        )

        sale_id = cursor.lastrowid

        # Save sale items and update stock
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
                WHERE id = ?
                """,
                (item["quantity"], item["product_id"])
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
        raise HTTPException(
            status_code=500,
            detail=str(e)
        )

    finally:
        conn.close()


# 2. Get all sales
@router.get("/")
def get_sales():

    conn = get_connection()

    try:
        rows = conn.execute(
            """
            SELECT *
            FROM sales
            ORDER BY id DESC
            """
        ).fetchall()

        return [dict(row) for row in rows]

    finally:
        conn.close()


# 3. Sales summary
# Keep this route before /{sale_id}
@router.get("/summary")
def sales_summary():

    conn = get_connection()

    try:
        result = conn.execute(
            """
            SELECT
                COUNT(*) AS total_sales,
                COALESCE(SUM(total_amount), 0) AS total_revenue,
                COALESCE(SUM(total_cost), 0) AS total_cost
            FROM sales
            """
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
def get_sale(sale_id: int):

    conn = get_connection()

    try:
        sale = conn.execute(
            """
            SELECT *
            FROM sales
            WHERE id = ?
            """,
            (sale_id,)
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
