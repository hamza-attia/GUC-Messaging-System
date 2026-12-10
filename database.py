import sqlite3
from pathlib import Path

DATABASE_NAME = Path(__file__).with_name("messenger.db")


# =====================================
# CONNECT TO DATABASE
# =====================================

def get_connection():

    connection = sqlite3.connect(DATABASE_NAME)

    connection.row_factory = sqlite3.Row

    return connection


# =====================================
# CREATE DATABASE TABLE
# =====================================

def initialize_database():

    connection = get_connection()

    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY NOT NULL,
                sender TEXT NOT NULL,
                receiver TEXT NOT NULL,
                message TEXT NOT NULL,
                timestamp TEXT NOT NULL
            )
        """)

        connection.commit()

    finally:
        connection.close()

    print("Database initialized successfully")


# =====================================
# SAVE MESSAGE
# =====================================


# =====================================
# SAVE MESSAGE (PREVENT DUPLICATES)
# =====================================

def save_message(message_data):

    connection = get_connection()

    try:

        cursor = connection.execute("""
            INSERT INTO messages
            (id, sender, receiver, message, timestamp)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(id) DO NOTHING
        """, (
            message_data["id"],
            message_data["sender"],
            message_data["receiver"],
            message_data["message"],
            message_data["timestamp"]
        ))

        connection.commit()

        # True means inserted successfully.
        # False means this message ID already existed.
        return cursor.rowcount == 1

    finally:
        connection.close()


# =====================================
# FIND MESSAGE BY ID
# =====================================

def get_message_by_id(message_id):

    connection = get_connection()

    try:

        row = connection.execute("""
            SELECT *
            FROM messages
            WHERE id = ?
        """, (message_id,)).fetchone()

        if row:
            return dict(row)

        return None

    finally:
        connection.close()




# =====================================
# RETRIEVE USER MESSAGES
# =====================================

def get_user_messages(username):

    connection = get_connection()

    try:
        rows = connection.execute("""
            SELECT *
            FROM messages
            WHERE sender = ? OR receiver = ?
            ORDER BY timestamp ASC, id ASC
        """, (username, username)).fetchall()

        return [dict(row) for row in rows]

    finally:
        connection.close()


# =====================================
# COUNT ALL MESSAGES
# =====================================

def count_messages():

    connection = get_connection()

    try:
        result = connection.execute("""
            SELECT COUNT(*) FROM messages
        """).fetchone()

        return result[0]

    finally:
        connection.close()


# =====================================
# TEST DATABASE
# =====================================

if __name__ == "__main__":

    initialize_database()

    print("Total messages:", count_messages())