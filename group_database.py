"""
Group chat storage (SQLite).

Three tables are added next to the existing `messages` table:

    groups          one row per group (id, name, creator)
    group_members   which usernames belong to which group
    group_messages  every message sent to a group, tagged with its group_id

Group messages live in their own table instead of `messages`, so direct
(one-to-one) chat is not affected and every group message is always linked
to exactly one group through `group_id`.
"""

from database import get_connection


# =====================================
# CREATE GROUP TABLES
# =====================================

def initialize_group_tables():

    connection = get_connection()

    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS groups (
                id TEXT PRIMARY KEY NOT NULL,
                name TEXT NOT NULL,
                creator TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)

        # A user can appear only once per group (composite primary key)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS group_members (
                group_id TEXT NOT NULL,
                username TEXT NOT NULL,
                joined_at TEXT NOT NULL,
                PRIMARY KEY (group_id, username),
                FOREIGN KEY (group_id) REFERENCES groups(id)
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS group_messages (
                id TEXT PRIMARY KEY NOT NULL,
                group_id TEXT NOT NULL,
                sender TEXT NOT NULL,
                message TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                FOREIGN KEY (group_id) REFERENCES groups(id)
            )
        """)

        connection.commit()

    finally:
        connection.close()

    print("Group tables initialized successfully")


# =====================================
# GROUPS AND MEMBERS
# =====================================

def create_group(group_data, members):
    """Save a new group and all its first members in one transaction."""

    connection = get_connection()

    try:
        connection.execute("""
            INSERT INTO groups (id, name, creator, created_at)
            VALUES (?, ?, ?, ?)
        """, (
            group_data["id"],
            group_data["name"],
            group_data["creator"],
            group_data["created_at"]
        ))

        for username in members:
            connection.execute("""
                INSERT OR IGNORE INTO group_members
                (group_id, username, joined_at)
                VALUES (?, ?, ?)
            """, (group_data["id"], username, group_data["created_at"]))

        connection.commit()

    finally:
        connection.close()


def add_group_member(group_id, username, joined_at):
    """Add a member. Returns False if the user was already in the group."""

    connection = get_connection()

    try:
        cursor = connection.execute("""
            INSERT OR IGNORE INTO group_members
            (group_id, username, joined_at)
            VALUES (?, ?, ?)
        """, (group_id, username, joined_at))

        connection.commit()

        # rowcount is 0 when INSERT OR IGNORE skipped a duplicate
        return cursor.rowcount == 1

    finally:
        connection.close()


def get_group(group_id):

    connection = get_connection()

    try:
        row = connection.execute("""
            SELECT * FROM groups WHERE id = ?
        """, (group_id,)).fetchone()

        return dict(row) if row else None

    finally:
        connection.close()


def get_group_members(group_id):

    connection = get_connection()

    try:
        rows = connection.execute("""
            SELECT username
            FROM group_members
            WHERE group_id = ?
            ORDER BY joined_at ASC, username ASC
        """, (group_id,)).fetchall()

        return [row["username"] for row in rows]

    finally:
        connection.close()


def is_group_member(group_id, username):

    connection = get_connection()

    try:
        row = connection.execute("""
            SELECT 1
            FROM group_members
            WHERE group_id = ? AND username = ?
        """, (group_id, username)).fetchone()

        return row is not None

    finally:
        connection.close()


def get_user_groups(username):
    """All groups the user belongs to, oldest first."""

    connection = get_connection()

    try:
        rows = connection.execute("""
            SELECT g.*
            FROM groups g
            JOIN group_members m ON m.group_id = g.id
            WHERE m.username = ?
            ORDER BY g.created_at ASC, g.id ASC
        """, (username,)).fetchall()

        return [dict(row) for row in rows]

    finally:
        connection.close()


# =====================================
# GROUP MESSAGES
# =====================================

def save_group_message(message_data):

    connection = get_connection()

    try:
        connection.execute("""
            INSERT INTO group_messages
            (id, group_id, sender, message, timestamp)
            VALUES (?, ?, ?, ?, ?)
        """, (
            message_data["id"],
            message_data["group_id"],
            message_data["sender"],
            message_data["message"],
            message_data["timestamp"]
        ))

        connection.commit()

    finally:
        connection.close()


def get_group_messages(group_id):
    """Full history of one group, in the order the messages were sent."""

    connection = get_connection()

    try:
        rows = connection.execute("""
            SELECT *
            FROM group_messages
            WHERE group_id = ?
            ORDER BY timestamp ASC, id ASC
        """, (group_id,)).fetchall()

        return [dict(row) for row in rows]

    finally:
        connection.close()


def count_group_messages():

    connection = get_connection()

    try:
        result = connection.execute("""
            SELECT COUNT(*) FROM group_messages
        """).fetchone()

        return result[0]

    finally:
        connection.close()
