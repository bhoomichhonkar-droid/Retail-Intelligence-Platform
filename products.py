
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import Optional
from business_db import get_connection

router = APIRouter(prefix="/products", tags=["Products"])


# Product input model
class Product(BaseModel):
    name: str
    sku: Optional[str] = None
    category: Optional[str] = None
    purchase_price: float = Field(default=0, ge=0)
    selling_price: float = Field(default=0, ge=0)
    stock_quantity: float = Field(default=0, ge=0)
    low_stock_limit: float = Field(default=5, ge=0)
    unit: str = "pcs"


# Add new product
@router.post("/")
def add_product(product: Product):

    conn = get_connection()

    try:
        cursor = conn.execute(
            """
            INSERT INTO products
            (name, sku, category, purchase_price,
             selling_price, stock_quantity,
             low_stock_limit, unit)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                product.name,
                product.sku,
                product.category,
                product.purchase_price,
                product.selling_price,
                product.stock_quantity,
                product.low_stock_limit,
                product.unit
            )
        )

        conn.commit()

        return {
            "message": "Product added successfully!",
            "product_id": cursor.lastrowid
        }

    except Exception as e:
        if "UNIQUE constraint failed" in str(e):
            raise HTTPException(409, "SKU already exists")
        raise HTTPException(500, str(e))

    finally:
        conn.close()


# Get all products
@router.get("/")
def get_products():

    conn = get_connection()

    try:
        rows = conn.execute(
            "SELECT * FROM products ORDER BY id DESC"
        ).fetchall()

        return {"products": [dict(row) for row in rows]}

    finally:
        conn.close()


# Get one product
@router.get("/{product_id}")
def get_product(product_id: int):

    conn = get_connection()

    try:
        row = conn.execute(
            "SELECT * FROM products WHERE id = ?",
            (product_id,)
        ).fetchone()

        if not row:
            raise HTTPException(404, "Product not found")

        return dict(row)

    finally:
        conn.close()


# Update product
@router.put("/{product_id}")
def update_product(product_id: int, product: Product):

    conn = get_connection()

    try:
        cursor = conn.execute(
            """
            UPDATE products
            SET name=?, sku=?, category=?,
                purchase_price=?, selling_price=?,
                stock_quantity=?, low_stock_limit=?, unit=?
            WHERE id=?
            """,
            (
                product.name,
                product.sku,
                product.category,
                product.purchase_price,
                product.selling_price,
                product.stock_quantity,
                product.low_stock_limit,
                product.unit,
                product_id
            )
        )

        if cursor.rowcount == 0:
            raise HTTPException(404, "Product not found")

        conn.commit()

        return {"message": "Product updated successfully!"}

    except HTTPException:
        raise

    except Exception as e:
        if "UNIQUE constraint failed" in str(e):
            raise HTTPException(409, "SKU already exists")
        raise HTTPException(500, str(e))

    finally:
        conn.close()


# Delete product
@router.delete("/{product_id}")
def delete_product(product_id: int):

    conn = get_connection()

    try:
        cursor = conn.execute(
            "DELETE FROM products WHERE id=?",
            (product_id,)
        )

        if cursor.rowcount == 0:
            raise HTTPException(404, "Product not found")

        conn.commit()

        return {"message": "Product deleted successfully!"}

    except HTTPException:
        raise

    except Exception:
        raise HTTPException(
            409,
            "Cannot delete product linked to existing transactions"
        )

    finally:
        conn.close()


# Low stock products
@router.get("/alerts/low-stock")
def low_stock_products():

    conn = get_connection()

    try:
        rows = conn.execute(
            """
            SELECT * FROM products
            WHERE stock_quantity <= low_stock_limit
            ORDER BY stock_quantity ASC
            """
        ).fetchall()

        return {
            "count": len(rows),
            "low_stock_products": [dict(row) for row in rows]
        }

    finally:
        conn.close()
