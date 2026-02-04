import sqlite3
from datetime import datetime

DB_NAME = "users.db"

# -------------------------
# DATABASE CONNECTION
# -------------------------
def get_connection():
    return sqlite3.connect(DB_NAME)


# -------------------------
# CREATE USERS TABLE
# -------------------------
def create_table():
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        created_at TEXT
    )
    """)

    conn.commit()
    conn.close()


# -------------------------
# INSERT USER (REGISTER)
# -------------------------
def create_user(username, password):
    conn = get_connection()
    cursor = conn.cursor()

    try:
        cursor.execute("""
        INSERT INTO users (username, password, created_at)
        VALUES (?, ?, ?)
        """, (username, password, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))

        conn.commit()
    except sqlite3.IntegrityError:
        # Username already exists
        pass
    finally:
        conn.close()


# -------------------------
# FETCH USER (LOGIN)
# -------------------------
def get_user(username, password):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
    SELECT * FROM users
    WHERE username = ? AND password = ?
    """, (username, password))

    user = cursor.fetchone()
    conn.close()

    return user
