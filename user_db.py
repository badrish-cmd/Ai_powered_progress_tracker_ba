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
        created_at TEXT,
        full_name TEXT DEFAULT '',
        email TEXT DEFAULT '',
        role TEXT DEFAULT '',
        organization TEXT DEFAULT ''
    )
    """)

    # Migrate existing tables that lack the new columns
    try:
        cursor.execute("ALTER TABLE users ADD COLUMN full_name TEXT DEFAULT ''")
    except sqlite3.OperationalError:
        pass
    try:
        cursor.execute("ALTER TABLE users ADD COLUMN email TEXT DEFAULT ''")
    except sqlite3.OperationalError:
        pass
    try:
        cursor.execute("ALTER TABLE users ADD COLUMN role TEXT DEFAULT ''")
    except sqlite3.OperationalError:
        pass
    try:
        cursor.execute("ALTER TABLE users ADD COLUMN organization TEXT DEFAULT ''")
    except sqlite3.OperationalError:
        pass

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


# -------------------------
# GET USER PROFILE
# -------------------------
def get_user_profile(username):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
    SELECT username, full_name, email, role, organization, created_at
    FROM users WHERE username = ?
    """, (username,))
    row = cursor.fetchone()
    conn.close()
    if row:
        return {
            "username": row[0],
            "name": row[1] or row[0],
            "email": row[2] or "",
            "role": row[3] or "",
            "org": row[4] or "",
            "created_at": row[5] or ""
        }
    return None


# -------------------------
# UPDATE USER PROFILE
# -------------------------
def update_user_profile(username, full_name, email, role, organization):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
    UPDATE users
    SET full_name = ?, email = ?, role = ?, organization = ?
    WHERE username = ?
    """, (full_name, email, role, organization, username))
    conn.commit()
    conn.close()


# -------------------------
# CHANGE PASSWORD
# -------------------------
def change_password(username, current_password, new_password):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
    SELECT id FROM users WHERE username = ? AND password = ?
    """, (username, current_password))
    user = cursor.fetchone()
    if not user:
        conn.close()
        return False
    cursor.execute("""
    UPDATE users SET password = ? WHERE username = ?
    """, (new_password, username))
    conn.commit()
    conn.close()
    return True
