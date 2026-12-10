
import sqlite3
from database import get_connection
from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)


# =====================================
# INITIALIZE USERS TABLE
# =====================================

def initialize_users_table():

    connection = get_connection()

    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
                    DEFAULT CURRENT_TIMESTAMP
            )
        """)

        connection.commit()

    finally:
        connection.close()

    print("Users table initialized successfully")


# =====================================
# FIND USER BY USERNAME
# =====================================

def get_user_by_username(username):

    connection = get_connection()

    try:
        row = connection.execute("""
            SELECT *
            FROM users
            WHERE username = ?
        """, (username,)).fetchone()

        if row:
            return dict(row)

        return None

    finally:
        connection.close()


# =====================================
# REGISTER NEW USER
# =====================================

def register_user(username, password):

    username = username.strip()

    # Validate username
    if not username:
        return {
            "ok": False,
            "error": "Username cannot be empty"
        }

    if len(username) < 3 or len(username) > 30:
        return {
            "ok": False,
            "error": "Username must be 3-30 characters"
        }

    # Validate password
    if len(password) < 8 or len(password) > 128:
        return {
            "ok": False,
            "error": "Password must be 8-128 characters"
        }

    # Check for existing username
    if get_user_by_username(username):
        return {
            "ok": False,
            "error": "Username already exists"
        }

    # Hash password
    password_hash = generate_password_hash(password)

    connection = get_connection()

    try:
        connection.execute("""
            INSERT INTO users (username, password_hash)
            VALUES (?, ?)
        """, (username, password_hash))

        connection.commit()

        return {
            "ok": True,
            "message": "Account created successfully"
        }

    except sqlite3.IntegrityError:

        return {
            "ok": False,
            "error": "Username already exists"
        }

    finally:
        connection.close()


# =====================================
# VERIFY USER PASSWORD
# =====================================

def verify_user(username, password):

    user = get_user_by_username(username.strip())

    if user is None:
        return False

    return check_password_hash(
        user["password_hash"],
        password
    )


# =====================================
# INITIALIZATION TEST
# =====================================

if __name__ == "__main__":

    initialize_users_table()
