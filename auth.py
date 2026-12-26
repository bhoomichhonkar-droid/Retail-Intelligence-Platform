
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from pwdlib import PasswordHash
import sqlite3

from business_db import get_connection

router = APIRouter(prefix="/auth", tags=["Authentication"])

password_hash = PasswordHash.recommended()


class RegisterRequest(BaseModel):
    business_name: str
    name: str
    email: str
    password: str


@router.post("/register")
def register_user(data: RegisterRequest):

    business_name = data.business_name.strip()
    name = data.name.strip()
    email = data.email.strip().lower()

    if not business_name or not name or not email:
        raise HTTPException(
            status_code=400,
            detail="All fields are required"
        )

    if "@" not in email:
        raise HTTPException(
            status_code=400,
            detail="Invalid email address"
        )

    if len(data.password) < 8:
        raise HTTPException(
            status_code=400,
            detail="Password must be at least 8 characters"
        )

    hashed_password = password_hash.hash(data.password)

    conn = get_connection()

    try:
        cursor = conn.execute(
            "INSERT INTO businesses (name) VALUES (?)",
            (business_name,)
        )

        business_id = cursor.lastrowid

        cursor = conn.execute("""
            INSERT INTO users
            (business_id, name, email, password_hash, role)
            VALUES (?, ?, ?, ?, ?)
        """, (
            business_id,
            name,
            email,
            hashed_password,
            "owner"
        ))

        user_id = cursor.lastrowid

        conn.commit()

        return {
            "message": "Business registered successfully",
            "business_id": business_id,
            "user_id": user_id,
            "business_name": business_name,
            "name": name,
            "email": email,
            "role": "owner"
        }

    except sqlite3.IntegrityError:
        conn.rollback()
        raise HTTPException(
            status_code=400,
            detail="Registration failed due to duplicate or invalid data"
        )

    finally:
        conn.close()
