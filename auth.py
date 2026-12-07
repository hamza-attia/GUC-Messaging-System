
from database import get_connection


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
# TEST USERS TABLE
# =====================================

if __name__ == "__main__":

    initialize_users_table()

    connection = get_connection()

    try:
        tables = connection.execute("""
            SELECT name FROM sqlite_master
            WHERE type = 'table'
        """).fetchall()

        print("Database tables:")

        for table in tables:
            print(table["name"])

    finally:
        connection.close()
