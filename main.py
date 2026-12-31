
import os
import json
import sqlite3
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Depends, UploadFile, File
from pydantic import BaseModel
from google import genai
from google.genai import types
from fastapi.middleware.cors import CORSMiddleware

from business_db import init_business_db, get_connection
from products import router as products_router
from sales import router as sales_router
from purchases import router as purchases_router
from expenses import router as expenses_router
from auth import router as auth_router, get_current_user

load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    raise RuntimeError("GEMINI_API_KEY not found in .env file")

client = genai.Client(api_key=api_key)

app = FastAPI(
    swagger_ui_parameters={"persistAuthorization": True}
)

app.include_router(products_router)
app.include_router(sales_router)
app.include_router(purchases_router)
app.include_router(expenses_router)
app.include_router(auth_router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5500",
        "http://localhost:5500"
    ],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

DB_NAME = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "chat_memory.db"
)


def init_db():
    conn = sqlite3.connect(DB_NAME)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            role TEXT NOT NULL,
            message TEXT NOT NULL
        )
    """)

    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_session
        ON messages(session_id, id)
    """)

    conn.commit()
    conn.close()


def save_message(session_id, role, message):
    conn = sqlite3.connect(DB_NAME)

    try:
        conn.execute("""
            INSERT INTO messages (session_id, role, message)
            VALUES (?, ?, ?)
        """, (session_id, role, message))

        conn.commit()
    finally:
        conn.close()


def get_history(session_id):
    conn = sqlite3.connect(DB_NAME)

    try:
        rows = conn.execute("""
            SELECT role, message
            FROM messages
            WHERE session_id = ?
            ORDER BY id
        """, (session_id,)).fetchall()
    finally:
        conn.close()

    return [
        types.Content(
            role=role,
            parts=[types.Part(text=message)]
        )
        for role, message in rows
    ]


def get_business_context(business_id):
    conn = get_connection()

    try:
        cursor = conn.cursor()

        products = cursor.execute("""
            SELECT name, category, stock_quantity,
                   low_stock_limit, unit,
                   purchase_price, selling_price
            FROM products
            WHERE business_id = ?
            ORDER BY name
            LIMIT 30
        """, (business_id,)).fetchall()

        sales = cursor.execute("""
            SELECT COUNT(*) AS total_sales,
                   COALESCE(SUM(total_amount), 0) AS revenue,
                   COALESCE(SUM(total_cost), 0) AS cost
            FROM sales
            WHERE business_id = ?
        """, (business_id,)).fetchone()

        expenses = cursor.execute("""
            SELECT category, SUM(amount) AS total
            FROM expenses
            WHERE business_id = ?
            GROUP BY category
        """, (business_id,)).fetchall()

        purchases = cursor.execute("""
            SELECT COUNT(*) AS total_purchases,
                   COALESCE(SUM(total_amount), 0) AS total_amount
            FROM purchases
            WHERE business_id = ?
        """, (business_id,)).fetchone()

        low_stock = cursor.execute("""
            SELECT name, stock_quantity, low_stock_limit, unit
            FROM products
            WHERE business_id = ?
            AND stock_quantity <= low_stock_limit
        """, (business_id,)).fetchall()

        return {
            "products": [dict(row) for row in products],
            "sales": dict(sales),
            "expenses_by_category": [dict(row) for row in expenses],
            "purchases": dict(purchases),
            "low_stock_products": [dict(row) for row in low_stock]
        }

    finally:
        conn.close()


@app.on_event("startup")
def startup():
    init_db()
    init_business_db()


class ChatRequest(BaseModel):
    message: str
    session_id: str
class ResetRequest(BaseModel):
    session_id: str


@app.get("/")
def home():
    return {"message": "Gemini AI Backend is Running!"}


@app.post("/chat")
def chat(
    request: ChatRequest,
    current_user: dict = Depends(get_current_user)
):
    try:
        business_id = current_user["business_id"]
        session_id = f"{business_id}:{request.session_id}"

        history = get_history(session_id)
        business_data = get_business_context(business_id)

        system_context = f"""
You are RetailIQ, an intelligent retail business assistant.

You are assisting a logged-in retail business.

Actual business database information:
{business_data}

Instructions:
1. Use actual business data when answering business questions.
2. Never invent sales, expenses, stock or profit numbers.
3. Clearly mention when information is unavailable.
4. Identify low-stock products and suggest restocking.
5. Explain calculations in simple language.
6. Give practical suggestions to improve retail operations.
7. Respond in the same language as the user.
"""

        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=history + [
                types.Content(
                    role="user",
                    parts=[types.Part(text=request.message)]
                )
            ],
            config=types.GenerateContentConfig(
                system_instruction=system_context
            )
        )

        reply = response.text

        if not reply:
            raise HTTPException(
                status_code=502,
                detail="Gemini returned an empty response"
            )

        save_message(session_id, "user", request.message)
        save_message(session_id, "model", reply)

        return {"reply": reply}

    except HTTPException:
        raise

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/reset")
def reset_chat(
    request: ResetRequest,
    current_user: dict = Depends(get_current_user)
):
    session_id = f"{current_user['business_id']}:{request.session_id}"

    conn = sqlite3.connect(DB_NAME)

    try:
        conn.execute(
            "DELETE FROM messages WHERE session_id = ?",
            (session_id,)
        )
        conn.commit()
    finally:
        conn.close()

    return {"message": "Conversation reset successfully!"}


@app.get("/history/{session_id}")
def chat_history(
    session_id: str,
    current_user: dict = Depends(get_current_user)
):
    scoped_session_id = f"{current_user['business_id']}:{session_id}"

    conn = sqlite3.connect(DB_NAME)

    try:
        rows = conn.execute("""
            SELECT role, message
            FROM messages
            WHERE session_id = ?
            ORDER BY id
        """, (scoped_session_id,)).fetchall()
    finally:
        conn.close()

    return {
        "history": [
            {"role": role, "message": message}
            for role, message in rows
        ]
    }


@app.get("/business/profit")
def business_profit(
    current_user: dict = Depends(get_current_user)
):
    conn = get_connection()

    try:
        cursor = conn.cursor()
        business_id = current_user["business_id"]

        cursor.execute("""
            SELECT COALESCE(SUM(total_amount - total_cost), 0)
            FROM sales
            WHERE business_id = ?
        """, (business_id,))

        gross_profit = cursor.fetchone()[0]

        cursor.execute("""
            SELECT COALESCE(SUM(amount), 0)
            FROM expenses
            WHERE business_id = ?
        """, (business_id,))

        total_expenses = cursor.fetchone()[0]

        return {
            "gross_profit": gross_profit,
            "total_expenses": total_expenses,
            "net_profit": gross_profit - total_expenses
        }

    finally:
        conn.close()

@app.get("/analytics/business-health")
def business_health(
    current_user: dict = Depends(get_current_user)
):
    business_id = current_user["business_id"]
    conn = get_connection()

    try:
        sales = conn.execute("""
            SELECT
                COUNT(*) AS total_sales,
                COALESCE(SUM(total_amount), 0) AS revenue,
                COALESCE(SUM(total_cost), 0) AS cost
            FROM sales
            WHERE business_id = ?
        """, (business_id,)).fetchone()

        expenses = conn.execute("""
            SELECT COALESCE(SUM(amount), 0) AS total
            FROM expenses
            WHERE business_id = ?
        """, (business_id,)).fetchone()

        inventory = conn.execute("""
            SELECT
                COUNT(*) AS total_products,
                SUM(CASE
                    WHEN stock_quantity <= low_stock_limit
                    THEN 1 ELSE 0
                END) AS low_stock
            FROM products
            WHERE business_id = ?
        """, (business_id,)).fetchone()

        revenue = float(sales["revenue"] or 0)
        cost = float(sales["cost"] or 0)
        total_expenses = float(expenses["total"] or 0)

        gross_profit = revenue - cost
        net_profit = gross_profit - total_expenses

        profit_margin = (
            (gross_profit / revenue) * 100
            if revenue > 0 else 0
        )

        total_products = int(inventory["total_products"] or 0)
        low_stock = int(inventory["low_stock"] or 0)

        inventory_risk = (
            (low_stock / total_products) * 100
            if total_products > 0 else 0
        )

        expense_pressure = (
            (total_expenses / revenue) * 100
            if revenue > 0 else (100 if total_expenses > 0 else 0)
        )

        has_business_data = (
            int(sales["total_sales"] or 0) > 0
            or total_products > 0
            or total_expenses > 0
        )

        if not has_business_data:
            return {
                "health_score": None,
                "health_status": "Insufficient Data",
                "total_sales": 0,
                "revenue": 0,
                "gross_profit": 0,
                "net_profit": 0,
                "profit_margin_percent": 0,
                "inventory_risk_percent": 0,
                "expense_pressure_percent": 0,
                "low_stock_products": 0,
                "recommendations": [{
                    "priority": "LOW",
                    "title": "Add business data",
                    "action": "Record sales, products and expenses to calculate business health."
                }]
            }

        score = 100

        if net_profit < 0:
            score -= 25

        if profit_margin < 10:
            score -= 20

        if inventory_risk > 50:
            score -= 25
        elif inventory_risk > 25:
            score -= 15
        elif inventory_risk > 0:
            score -= 8

        if expense_pressure > 50:
            score -= 20
        elif expense_pressure > 30:
            score -= 10

        score = max(0, min(100, score))

        recommendations = []

        if net_profit < 0:
            recommendations.append({
                "priority": "HIGH",
                "title": "Improve profitability",
                "action": "Your expenses exceed gross profit. Review operating costs and product margins."
            })

        if profit_margin < 10:
            recommendations.append({
                "priority": "HIGH",
                "title": "Review product margins",
                "action": "Check purchase and selling prices to improve gross profit margin."
            })

        if low_stock > 0:
            recommendations.append({
                "priority": "HIGH",
                "title": "Restock inventory",
                "action": f"{low_stock} products are at or below their low-stock limits. Review reorder suggestions."
            })

        if expense_pressure > 30:
            recommendations.append({
                "priority": "MEDIUM",
                "title": "Monitor expenses",
                "action": "Operating expenses are high compared with recorded sales revenue."
            })

        if not recommendations:
            recommendations.append({
                "priority": "LOW",
                "title": "Maintain performance",
                "action": "Continue monitoring sales, margins and stock levels."
            })

        return {
            "health_score": score,
            "health_status": (
                "Healthy" if score >= 75
                else "Needs Attention" if score >= 45
                else "Critical"
            ),
            "total_sales": int(sales["total_sales"] or 0),
            "revenue": round(revenue, 2),
            "gross_profit": round(gross_profit, 2),
            "net_profit": round(net_profit, 2),
            "profit_margin_percent": round(profit_margin, 2),
            "inventory_risk_percent": round(inventory_risk, 2),
            "expense_pressure_percent": round(expense_pressure, 2),
            "low_stock_products": low_stock,
            "recommendations": recommendations[:3]
        }

    finally:
        conn.close()

        # RETAIL ANALYTICS

@app.get("/analytics/sales-trends")
def sales_trends(
    current_user: dict = Depends(get_current_user)
):
    conn = get_connection()
    business_id = current_user["business_id"]

    try:
        rows = conn.execute("""
            SELECT
                DATE(sale_date) AS date,
                COUNT(id) AS total_orders,
                SUM(total_amount) AS revenue,
                SUM(total_amount - total_cost) AS profit
            FROM sales
            WHERE business_id = ?
            GROUP BY DATE(sale_date)
            ORDER BY date ASC
        """, (business_id,)).fetchall()

        return {
            "trends": [dict(row) for row in rows]
        }

    finally:
        conn.close()




@app.get("/analytics/best-sellers")
def best_sellers(
    current_user: dict = Depends(get_current_user)
):
    conn = get_connection()
    business_id = current_user["business_id"]

    try:
        rows = conn.execute("""
            SELECT
                p.id,
                p.name,
                p.sku,
                SUM(si.quantity) AS units_sold,
                SUM(si.subtotal) AS revenue
            FROM sale_items si
            JOIN products p
                ON p.id = si.product_id
                AND p.business_id = si.business_id
            WHERE si.business_id = ?
            GROUP BY p.id, p.name, p.sku
            ORDER BY units_sold DESC
            LIMIT 10
        """, (business_id,)).fetchall()

        return {
            "best_sellers": [dict(row) for row in rows]
        }

    finally:
        conn.close()

@app.get("/analytics/reorder-suggestions")
def reorder_suggestions(
    current_user: dict = Depends(get_current_user)
):
    conn = get_connection()
    business_id = current_user["business_id"]

    try:
        rows = conn.execute("""
            SELECT
                p.id,
                p.name,
                p.sku,
                p.stock_quantity,
                p.low_stock_limit,
                p.unit,
                COALESCE(SUM(
                    CASE
                        WHEN s.sale_date >= datetime('now', '-30 days')
                        THEN si.quantity
                        ELSE 0
                    END
                ), 0) AS units_sold_30_days
            FROM products p
            LEFT JOIN sale_items si
                ON si.product_id = p.id
                AND si.business_id = p.business_id
            LEFT JOIN sales s
                ON s.id = si.sale_id
                AND s.business_id = p.business_id
            WHERE p.business_id = ?
            GROUP BY p.id
            ORDER BY p.stock_quantity ASC
        """, (business_id,)).fetchall()

        suggestions = []

        for row in rows:
            item = dict(row)
            stock = float(item["stock_quantity"] or 0)
            limit = float(item["low_stock_limit"] or 0)
            monthly_sales = float(item["units_sold_30_days"] or 0)

            if stock <= limit:
                suggested_order = max(
                    0,
                    round(monthly_sales + limit - stock)
                )

                suggestions.append({
                    "product_id": item["id"],
                    "product_name": item["name"],
                    "sku": item["sku"],
                    "current_stock": stock,
                    "low_stock_limit": limit,
                    "units_sold_30_days": monthly_sales,
                    "suggested_order_quantity": suggested_order,
                    "unit": item["unit"],
                    "status": "OUT OF STOCK" if stock <= 0 else "LOW STOCK"
                })

        return {
            "total_products_to_reorder": len(suggestions),
            "suggestions": suggestions
        }

    finally:
        conn.close()

@app.get("/analytics/product-profitability")
def product_profitability(
    current_user: dict = Depends(get_current_user)
):
    business_id = current_user["business_id"]
    conn = get_connection()

    try:
        rows = conn.execute("""
            SELECT
                p.id AS product_id,
                p.name AS product_name,
                p.sku,
                COALESCE(SUM(si.quantity), 0) AS units_sold,
                COALESCE(SUM(si.subtotal), 0) AS revenue,
                COALESCE(SUM(si.quantity * si.cost_price), 0) AS total_cost,
                COALESCE(
                    SUM(si.subtotal) -
                    SUM(si.quantity * si.cost_price), 0
                ) AS gross_profit
            FROM products p
            LEFT JOIN sale_items si
                ON si.product_id = p.id
                AND si.business_id = p.business_id
            WHERE p.business_id = ?
            GROUP BY p.id, p.name, p.sku
            ORDER BY gross_profit DESC
        """, (business_id,)).fetchall()

        products_data = []

        for row in rows:
            item = dict(row)
            revenue = float(item["revenue"] or 0)
            profit = float(item["gross_profit"] or 0)

            item["profit_margin_percent"] = round(
                (profit / revenue) * 100, 2
            ) if revenue > 0 else 0

            item["revenue"] = round(revenue, 2)
            item["total_cost"] = round(
                float(item["total_cost"] or 0), 2
            )
            item["gross_profit"] = round(profit, 2)

            products_data.append(item)

        return {
            "products": products_data,
            "total_products_analyzed": len(products_data)
        }

    finally:
        conn.close()


@app.post("/purchases/scan-invoice")
async def scan_purchase_invoice(
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user)
):
    allowed_types = {
        "image/jpeg",
        "image/png",
        "image/webp",
        "application/pdf"
    }

    if file.content_type not in allowed_types:
        raise HTTPException(
            status_code=400,
            detail="Only JPG, PNG, WEBP and PDF invoices are supported."
        )

    file_bytes = await file.read()

    if not file_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    if len(file_bytes) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File size must be under 10 MB.")

    prompt = """
    Extract purchase invoice information from this document.

    Return ONLY valid JSON in this exact structure:
    {
      "supplier_name": "",
      "invoice_number": "",
      "items": [
        {
          "product_name": "",
          "quantity": 0,
          "purchase_price": 0
        }
      ]
    }

    Rules:
    - Extract actual product names, quantities and per-unit purchase prices.
    - Do not invent missing values. Use null when unavailable.
    - Do not include tax as a product.
    - Return an empty items array if no products are found.
    """

    try:
        invoice_part = types.Part.from_bytes(
            data=file_bytes,
            mime_type=file.content_type
        )

        
        response = None
        model_errors = []

        for model_name in [
            "gemini-3.5-flash-lite",
            "gemini-3.8-flash"
        ]:
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=[prompt, invoice_part],
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json"
                    )
                )
                if response.text:
                    break

            except Exception as model_error:
                model_errors.append(
                    f"{model_name}: {str(model_error)}"
                )

        if response is None or not response.text:
            raise RuntimeError(
                "All invoice scanning models failed: "
                + " | ".join(model_errors)
            )

        extracted = json.loads(response.text)


    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Invoice scanning failed: {str(e)}"
        )

    business_id = current_user["business_id"]
    conn = get_connection()

    try:
        cursor = conn.cursor()

        cursor.execute(
            "SELECT id, name FROM products WHERE business_id = ?",
            (business_id,)
        )
        products = cursor.fetchall()

        cursor.execute(
            "SELECT id, name FROM suppliers WHERE business_id = ?",
            (business_id,)
        )
        suppliers = cursor.fetchall()

        supplier_name = extracted.get("supplier_name")
        supplier_match = next(
            (
                {"id": s["id"], "name": s["name"]}
                for s in suppliers
                if supplier_name and s["name"].strip().lower() == supplier_name.strip().lower()
            ),
            None
        )

        matched_items = []

        for item in extracted.get("items", []):
            product_name = item.get("product_name") or ""

            match = next(
                (
                    {"id": p["id"], "name": p["name"]}
                    for p in products
                    if product_name.strip().lower() == p["name"].strip().lower()
                ),
                None
            )

            matched_items.append({
                "product_name": product_name,
                "quantity": item.get("quantity"),
                "purchase_price": item.get("purchase_price"),
                "matched_product": match
            })

        return {
            "supplier_name": supplier_name,
            "invoice_number": extracted.get("invoice_number"),
            "matched_supplier": supplier_match,
            "items": matched_items,
            "message": "Invoice scanned. Review the extracted details before creating the purchase."
        }

    finally:
        conn.close()