import csv
import io
import sqlite3
import re
from unicodedata import category
from fastapi import APIRouter, HTTPException, Depends, UploadFile, File
from pydantic import BaseModel, Field
from typing import Optional
from openpyxl import load_workbook

from business_db import get_connection
from auth import get_current_user

router = APIRouter(prefix="/products", tags=["Products"])


class Product(BaseModel):
    name: str
    sku: Optional[str] = None
    category: Optional[str] = None
    purchase_price: float = Field(default=0, ge=0)
    selling_price: float = Field(default=0, ge=0)
    stock_quantity: float = Field(default=0, ge=0)
    low_stock_limit: float = Field(default=5, ge=0)
    unit: str = "pcs"


def normalize_header(value):
    text = str(value or "").strip().lower()
    text = re.sub(r"[^a-z0-9]+", "_", text).strip("_")

    aliases = {
        "product": "name",
        "product_name": "name",
        "item": "name",
        "item_name": "name",
        "product_title": "name",

        "code": "sku",
        "product_code": "sku",
        "barcode": "sku",

        "mrp": "selling_price",
        "price": "selling_price",
        "rate": "selling_price",
        "sale_price": "selling_price",
        "retail_price": "selling_price",

        "cost": "purchase_price",
        "cost_price": "purchase_price",
        "buying_price": "purchase_price",
        "purchase_rate": "purchase_price",

        "qty": "stock_quantity",
        "quantity": "stock_quantity",
        "stock": "stock_quantity",
        "available_stock": "stock_quantity",
        "current_stock": "stock_quantity",

        "reorder_level": "low_stock_limit",
        "minimum_stock": "low_stock_limit",
        "min_stock": "low_stock_limit",

        "measurement_unit": "unit",
        "uom": "unit",
        "product_category": "category"
    }

    return aliases.get(text, text)


def parse_number(value, default, field_name):
    if value is None or str(value).strip() == "":
        return default
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{field_name} must be a number")
    if number < 0:
        raise ValueError(f"{field_name} cannot be negative")
    return number


# Bulk import: CSV or XLSX. Place before /{product_id} to avoid route conflicts.
@router.post("/import")
async def import_products(
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user)
):
    filename = (file.filename or "").lower()
    if not (filename.endswith(".csv") or filename.endswith(".xlsx")):
        raise HTTPException(400, "Upload a .csv or .xlsx file")

    raw = await file.read()
    if not raw:
        raise HTTPException(400, "The uploaded file is empty")
    if len(raw) > 10 * 1024 * 1024:
        raise HTTPException(413, "File is too large. Maximum size is 10 MB")

    try:
        if filename.endswith(".csv"):
            text = raw.decode("utf-8-sig")
            reader = csv.reader(io.StringIO(text))
            rows = list(reader)
        else:
            workbook = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
            sheet = workbook.active
            rows = list(sheet.iter_rows(values_only=True))
            workbook.close()
    except Exception:
        raise HTTPException(400, "Could not read file. Check that it is a valid CSV or XLSX file")
    finally:
        await file.close()

    if not rows or not rows[0]:
        raise HTTPException(400, "The file must contain a header row")

    headers = [normalize_header(value) for value in rows[0]]
    if "name" not in headers:
        raise HTTPException(400, "Required column missing: name")

    allowed = {
        "name", "sku", "category", "purchase_price",
        "selling_price", "stock_quantity", "low_stock_limit", "unit"
    }
    header_positions = {header: index for index, header in enumerate(headers) if header in allowed}

    business_id = current_user["business_id"]
    conn = get_connection()
    imported = 0
    errors = []

    try:
        for row_number, row in enumerate(rows[1:], start=2):
            if not row or all(value is None or str(value).strip() == "" for value in row):
                continue

            values = {
                key: (row[index] if index < len(row) else None)
                for key, index in header_positions.items()
            }

            try:
                name = str(values.get("name") or "").strip()
                if not name:
                    raise ValueError("name is required")

                sku_value = values.get("sku")
                sku = str(sku_value).strip() if sku_value is not None else ""
                sku = sku or None

                category_value = values.get("category")
                category = str(category_value).strip() if category_value is not None else ""
                category = category or None

                unit_value = values.get("unit")
                unit = str(unit_value).strip() if unit_value is not None else ""
                unit = unit or "pcs"

                existing = None
                if sku:
                    existing = conn.execute(
                        """
                        SELECT * FROM products
                        WHERE business_id=? AND sku=?
                        """,
                        (business_id, sku)
                    ).fetchone()

                purchase_price = parse_number(
                    values.get("purchase_price"),
                    existing["purchase_price"] if existing else 0,
                    "purchase_price"
                )

                selling_price = parse_number(
                    values.get("selling_price"),
                    existing["selling_price"] if existing else 0,
                    "selling_price"
                )

                stock_quantity = parse_number(
                    values.get("stock_quantity"),
                    existing["stock_quantity"] if existing else 0,
                    "stock_quantity"
                )

                low_stock_limit = parse_number(
                    values.get("low_stock_limit"),
                    existing["low_stock_limit"] if existing else 5,
                    "low_stock_limit"
                )

                if existing:
                    category = category or existing["category"]
                    unit = unit or existing["unit"]

                    conn.execute(
                        """
                        UPDATE products
                        SET name=?, category=?, purchase_price=?,
                            selling_price=?, stock_quantity=?,
                            low_stock_limit=?, unit=?
                        WHERE id=? AND business_id=?
                        """,
                        (
                            name, category, purchase_price,
                            selling_price, stock_quantity,
                            low_stock_limit, unit,
                            existing["id"], business_id
                        )
                    )
                else:
                    conn.execute(
                        """
                        INSERT INTO products
                        (business_id, name, sku, category, purchase_price,
                         selling_price, stock_quantity, low_stock_limit, unit)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            business_id, name, sku, category,
                            purchase_price, selling_price,
                            stock_quantity, low_stock_limit, unit
                        )
                    )

                imported += 1

            except sqlite3.IntegrityError:
                errors.append({"row": row_number, "reason": "Duplicate SKU; existing product was not changed"})
            except ValueError as error:
                errors.append({"row": row_number, "reason": str(re.error)})

        conn.commit()
        return {
            "message": "Product import completed",
            "imported": imported,
            "skipped": len(errors),
            "errors": errors
        }
    except Exception:
        conn.rollback()
        raise HTTPException(500, "Product import failed. No imported rows were saved.")
    finally:
        conn.close()


@router.post("/")
def add_product(
    product: Product,
    current_user: dict = Depends(get_current_user)
):
    business_id = current_user["business_id"]
    conn = get_connection()
    try:
        cursor = conn.execute(
            """
            INSERT INTO products
            (business_id, name, sku, category, purchase_price,
             selling_price, stock_quantity, low_stock_limit, unit)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                business_id, product.name, product.sku, product.category,
                product.purchase_price, product.selling_price,
                product.stock_quantity, product.low_stock_limit, product.unit
            )
        )
        conn.commit()
        return {"message": "Product added successfully!", "product_id": cursor.lastrowid}
    except Exception as e:
        if "UNIQUE constraint failed" in str(e):
            raise HTTPException(409, "SKU already exists")
        raise HTTPException(500, str(e))
    finally:
        conn.close()


@router.get("/")
def get_products(current_user: dict = Depends(get_current_user)):
    business_id = current_user["business_id"]
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM products WHERE business_id = ? ORDER BY id DESC",
            (business_id,)
        ).fetchall()
        return {"products": [dict(row) for row in rows]}
    finally:
        conn.close()


# Keep fixed paths before /{product_id}.
@router.get("/alerts/low-stock")
def low_stock_products(current_user: dict = Depends(get_current_user)):
    business_id = current_user["business_id"]
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT * FROM products
            WHERE business_id = ? AND stock_quantity <= low_stock_limit
            ORDER BY stock_quantity ASC
            """,
            (business_id,)
        ).fetchall()
        return {"count": len(rows), "low_stock_products": [dict(row) for row in rows]}
    finally:
        conn.close()


@router.get("/{product_id}")
def get_product(product_id: int, current_user: dict = Depends(get_current_user)):
    business_id = current_user["business_id"]
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM products WHERE id = ? AND business_id = ?",
            (product_id, business_id)
        ).fetchone()
        if not row:
            raise HTTPException(404, "Product not found")
        return dict(row)
    finally:
        conn.close()


@router.put("/{product_id}")
def update_product(
    product_id: int,
    product: Product,
    current_user: dict = Depends(get_current_user)
):
    business_id = current_user["business_id"]
    conn = get_connection()
    try:
        cursor = conn.execute(
            """
            UPDATE products
            SET name=?, sku=?, category=?, purchase_price=?,
                selling_price=?, stock_quantity=?, low_stock_limit=?, unit=?
            WHERE id=? AND business_id=?
            """,
            (
                product.name, product.sku, product.category,
                product.purchase_price, product.selling_price,
                product.stock_quantity, product.low_stock_limit,
                product.unit, product_id, business_id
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


@router.delete("/{product_id}")
def delete_product(product_id: int, current_user: dict = Depends(get_current_user)):
    business_id = current_user["business_id"]
    conn = get_connection()
    try:
        cursor = conn.execute(
            "DELETE FROM products WHERE id = ? AND business_id = ?",
            (product_id, business_id)
        )
        if cursor.rowcount == 0:
            raise HTTPException(404, "Product not found")
        conn.commit()
        return {"message": "Product deleted successfully!"}
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(409, "Cannot delete product linked to existing transactions")
    finally:
        conn.close()
