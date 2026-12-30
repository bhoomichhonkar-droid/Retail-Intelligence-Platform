
import os
import sqlite3
import jwt

from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv

from fastapi import APIRouter, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from pwdlib import PasswordHash

from business_db import get_connection


router = APIRouter(prefix="/auth", tags=["Authentication"])

password_hash = PasswordHash.recommended()

bearer_scheme = HTTPBearer(auto_error=False)


# ================= REQUEST MODELS =================

class RegisterRequest(BaseModel):
    business_name: str
    name: str
    email: str
    password: str


class LoginRequest(BaseModel):
    business_id: int
    email: str
    password: str


# ================= ENVIRONMENT CONFIG =================

def get_jwt_secret():
    load_dotenv(
        os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            ".env"
        )
    )

    secret = os.getenv("JWT_SECRET_KEY")

    if not secret:
        raise HTTPException(
            status_code=500,
            detail="JWT secret configuration missing"
        )

    return secret


# ================= REGISTER =================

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


# ================= LOGIN =================

@router.post("/login")
def login_user(data: LoginRequest):

    email = data.email.strip().lower()

    if data.business_id <= 0:
        raise HTTPException(
            status_code=400,
            detail="Invalid business ID"
        )

    conn = get_connection()

    try:
        user = conn.execute("""
            SELECT id, business_id, name, email, password_hash, role
            FROM users
            WHERE business_id = ? AND email = ?
        """, (
            data.business_id,
            email
        )).fetchone()

        if not user:
            raise HTTPException(
                status_code=401,
                detail="Invalid business ID, email or password"
            )

        if not password_hash.verify(
            data.password,
            user["password_hash"]
        ):
            raise HTTPException(
                status_code=401,
                detail="Invalid business ID, email or password"
            )

        expires_at = datetime.now(timezone.utc) + timedelta(hours=12)

        payload = {
            "sub": str(user["id"]),
            "user_id": user["id"],
            "business_id": user["business_id"],
            "role": user["role"],
            "exp": expires_at
        }

        token = jwt.encode(
            payload,
            get_jwt_secret(),
            algorithm="HS256"
        )

        return {
            "message": "Login successful",
            "access_token": token,
            "token_type": "bearer",
            "expires_in": 43200,
            "user": {
                "id": user["id"],
                "business_id": user["business_id"],
                "name": user["name"],
                "email": user["email"],
                "role": user["role"]
            }
        }

    finally:
        conn.close()


# ================= JWT TOKEN VERIFICATION =================

def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme)
):

    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"}
        )

    secret = get_jwt_secret()

    try:
        payload = jwt.decode(
            credentials.credentials,
            secret,
            algorithms=["HS256"]
        )

        user_id = int(payload["user_id"])
        business_id = int(payload["business_id"])

    except (jwt.InvalidTokenError, KeyError, TypeError, ValueError):
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"}
        )

    conn = get_connection()

    try:
        user = conn.execute("""
            SELECT id, business_id, name, email, role
            FROM users
            WHERE id = ? AND business_id = ?
        """, (
            user_id,
            business_id
        )).fetchone()

        if not user:
            raise HTTPException(
                status_code=401,
                detail="User not found or access revoked"
            )

        return dict(user)

    finally:
        conn.close()


# ================= CURRENT USER =================

@router.get("/me")
def get_my_account(
    current_user: dict = Depends(get_current_user)
):
    return {
        "message": "Authentication successful",
        "user": current_user
    }
