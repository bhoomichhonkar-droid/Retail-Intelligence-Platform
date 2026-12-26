
import sqlite3
from datetime import date
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from business_db import get_connection

router = APIRouter(prefix="/expenses", tags=["Expense Management"])


class ExpenseRequest(BaseModel):
    title: str
    category: str
    amount: float = Field(gt=0)
    description: Optional[str] = None
    expense_date: Optional[str] = None


@router.post("/")
def add_expense(expense: ExpenseRequest):
    if not expense.title.strip():
        raise HTTPException(status_code=400, detail="Title cannot be empty")

    if not expense.category.strip():
        raise HTTPException(status_code=400, detail="Category cannot be empty")

    expense_date = expense.expense_date or date.today().isoformat()

    conn = get_connection()

    try:
        cursor = conn.cursor()

        cursor.execute("""
            INSERT INTO expenses
            (title, category, amount, description, expense_date)
            VALUES (?, ?, ?, ?, ?)
        """, (
            expense.title.strip(),
            expense.category.strip(),
            expense.amount,
            expense.description,
            expense_date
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

    except sqlite3.Error as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=str(e))

    finally:
        conn.close()


@router.get("/")
def get_expenses():
    conn = get_connection()

    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM expenses ORDER BY id DESC")
        expenses = [dict(row) for row in cursor.fetchall()]

        return {"expenses": expenses}

    finally:
        conn.close()


@router.get("/summary")
def expense_summary():
    conn = get_connection()

    try:
        cursor = conn.cursor()

        cursor.execute("""
            SELECT
                COALESCE(SUM(amount), 0) AS total_expenses,
                COUNT(*) AS total_records
            FROM expenses
        """)

        summary = dict(cursor.fetchone())

        cursor.execute("""
            SELECT category, SUM(amount) AS total_amount
            FROM expenses
            GROUP BY category
        """)

        summary["category_wise"] = [
            dict(row) for row in cursor.fetchall()
        ]

        return summary

    finally:
        conn.close()


@router.delete("/{expense_id}")
def delete_expense(expense_id: int):
    conn = get_connection()

    try:
        cursor = conn.cursor()

        cursor.execute(
            "DELETE FROM expenses WHERE id = ?",
            (expense_id,)
        )

        if cursor.rowcount == 0:
            raise HTTPException(
                status_code=404,
                detail="Expense not found"
            )

        conn.commit()

        return {"message": "Expense deleted successfully!"}

    finally:
        conn.close()
