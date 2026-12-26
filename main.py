
import os
import sqlite3
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from google import genai
from google.genai import types
from fastapi.middleware.cors import CORSMiddleware
from business_db import init_business_db, get_connection
from products import router as products_router
from sales import router as sales_router
from purchases import router as purchases_router
from expenses import router as expenses_router
from auth import router as auth_router

# Load environment variables
load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    raise RuntimeError("GEMINI_API_KEY not found in .env file")

# Gemini client
client = genai.Client(api_key=api_key)

# FastAPI app
app = FastAPI()
app.include_router(products_router)
app.include_router(sales_router)
app.include_router(purchases_router)
app.include_router(expenses_router)
app.include_router(auth_router)

# CORS Configuration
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

# SQLite database
DB_NAME = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "chat_memory.db"
)


# Create database table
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


# Save message in database
def save_message(session_id, role, message):
    conn = sqlite3.connect(DB_NAME)

    conn.execute(
        """
        INSERT INTO messages (session_id, role, message)
        VALUES (?, ?, ?)
        """,
        (session_id, role, message)
    )

    conn.commit()
    conn.close()


# Get previous conversation
def get_history(session_id):
    conn = sqlite3.connect(DB_NAME)

    rows = conn.execute(
        """
        SELECT role, message
        FROM messages
        WHERE session_id = ?
        ORDER BY id
        """,
        (session_id,)
    ).fetchall()

    conn.close()

    history = []

    for role, message in rows:
        history.append(
            types.Content(
                role=role,
                parts=[types.Part(text=message)]
            )
        )

    return history


# Initialize database when app starts
@app.on_event("startup")
def startup():
    init_db()
    init_business_db()


# Request model
class ChatRequest(BaseModel):
    message: str
    session_id: str


# Home route
@app.get("/")
def home():
    return {
        "message": "Gemini AI Backend is Running!"
    }


# Chat API with permanent memory
@app.post("/chat")
def chat(request: ChatRequest):

    try:
        session_id = request.session_id

        # Get previous messages from SQLite
        history = get_history(session_id)

        # Generate Gemini response
        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=history + [
                types.Content(
                    role="user",
                    parts=[
                        types.Part(text=request.message)
                    ]
                )
            ]
        )

        reply = response.text

        if not reply:
            raise HTTPException(
                status_code=502,
                detail="Gemini returned an empty response"
            )

        # Save both messages permanently
        save_message(
            session_id,
            "user",
            request.message
        )

        save_message(
            session_id,
            "model",
            reply
        )

        return {
            "reply": reply
        }

    except HTTPException:
        raise

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=str(e)
        )


# Reset conversation
@app.post("/reset")
def reset_chat(request: ChatRequest):

    conn = sqlite3.connect(DB_NAME)

    conn.execute(
        "DELETE FROM messages WHERE session_id = ?",
        (request.session_id,)
    )

    conn.commit()
    conn.close()

    return {
        "message": "Conversation reset successfully!"
    }


# Get chat history
@app.get("/history/{session_id}")
def chat_history(session_id: str):

    conn = sqlite3.connect(DB_NAME)

    rows = conn.execute(
        """
        SELECT role, message
        FROM messages
        WHERE session_id = ?
        ORDER BY id
        """,
        (session_id,)
    ).fetchall()

    conn.close()

    return {
        "history": [
            {
                "role": role,
                "message": message
            }
            for role, message in rows
        ]
    }


@app.get("/business/profit")
def business_profit():
    conn = get_connection()

    try:
        cursor = conn.cursor()

        cursor.execute("""
            SELECT COALESCE(SUM(total_amount - total_cost), 0)
            FROM sales
        """)
        gross_profit = cursor.fetchone()[0]

        cursor.execute("""
            SELECT COALESCE(SUM(amount), 0)
            FROM expenses
        """)
        total_expenses = cursor.fetchone()[0]

        return {
            "gross_profit": gross_profit,
            "total_expenses": total_expenses,
            "net_profit": gross_profit - total_expenses
        }

    finally:
        conn.close()
