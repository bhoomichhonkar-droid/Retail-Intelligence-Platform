
import sqlite3
from datetime import date
from typing import Optional

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field

from business_db import get_connection
from auth import get_current_user

router = APIRouter(prefix="/expenses", tags=["Expense Management"])


class ExpenseRequest(BaseModel):
    title: str
    category: str
    amount: float = Field(gt=0)
    description: Optional[str] = None
    expense_date: Optional[str] = None


@router.post("/")
def add_expense(
    expense: ExpenseRequest,
    current_user: dict = Depends(get_current_user)
):
    if not expense.title.strip():
        raise HTTPException(status_code=400, detail="Title cannot be empty")

    if not expense.category.strip():
        raise HTTPException(status_code=400, detail="Category cannot be empty")

    conn = get_connection()

    try:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO expenses
            (business_id, title, category, amount, description, expense_date)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            current_user["business_id"],
            expense.title.strip(),
            expense.category.strip(),
            expense.amount,
            expense.description,
            expense.expense_date or date.today().isoformat()
        ))

        expense_id = cursor.lastrowid
        conn.commit()

        return {
            "message": "Expense added successfully!",
            "expense_id": expense_id,
            "title": expense.title,
            "amount": expense.amount,
            "category": expense.category
        }

    except sqlite3.Error:
        conn.rollback()
        raise HTTPException(status_code=500, detail="Database operation failed")

    finally:
        conn.close()


@router.get("/")
def get_expenses(current_user: dict = Depends(get_current_user)):
    conn = get_connection()

    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM expenses
            WHERE business_id = ?
            ORDER BY id DESC
        """, (current_user["business_id"],))

        return {"expenses": [dict(row) for row in cursor.fetchall()]}

    finally:
        conn.close()


@router.get("/summary")
def expense_summary(current_user: dict = Depends(get_current_user)):
    conn = get_connection()

    try:
        cursor = conn.cursor()
        business_id = current_user["business_id"]

        cursor.execute("""
            SELECT
                COALESCE(SUM(amount), 0) AS total_expenses,
                COUNT(*) AS total_records
            FROM expenses
            WHERE business_id = ?
        """, (business_id,))

        summary = dict(cursor.fetchone())

        cursor.execute("""
            SELECT category, SUM(amount) AS total_amount
            FROM expenses
            WHERE business_id = ?
            GROUP BY category
        """, (business_id,))

        summary["category_wise"] = [
            dict(row) for row in cursor.fetchall()
        ]

        return summary

    finally:
        conn.close()


@router.delete("/{expense_id}")
def delete_expense(
    expense_id: int,
    current_user: dict = Depends(get_current_user)
):
    conn = get_connection()

    try:
        cursor = conn.cursor()
        cursor.execute("""
            DELETE FROM expenses
            WHERE id = ? AND business_id = ?
        """, (expense_id, current_user["business_id"]))

        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Expense not found")

        conn.commit()
        return {"message": "Expense deleted successfully!"}

    finally:
        conn.close()
