import os
from flask import Flask, render_template, request, jsonify
from flask_socketio import SocketIO
from threading import RLock
from uuid import uuid4
from datetime import datetime
import time
from stats import record_message, get_statistics
from auth import (
    initialize_users_table,
    register_user,
    get_user_by_username
)

from auth_sessions import (
    login_user,
    logout_user,
    get_session_user
)

from database import (
    initialize_database,
    save_message,
    get_user_messages,
    count_messages,
    get_message_by_id
)

from group_chat import register_group_chat

app = Flask(__name__)
allowed_origins = None

if os.getenv("CODESPACES") == "true":
    allowed_origins = [
        "https://localhost:5000",
        "http://localhost:5000",
        "http://127.0.0.1:5000",
        f"https://{os.getenv('CODESPACE_NAME')}-5000.{os.getenv('GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN', 'app.github.dev')}"
    ]

socketio = SocketIO(
    app,
    async_mode="threading",
    cors_allowed_origins=allowed_origins,
    logger=True,
    engineio_logger=True
)


connected_users = {}
http_users = {}
websocket_sessions = {}
lock = RLock()

# Initialize SQLite database
initialize_database()
initialize_users_table()

# Group chat feature (WebSocket events + HTTP routes), see group_chat.py
register_group_chat(app, socketio, connected_users, http_users, lock)


@app.route("/")
def home():
    return render_template("index.html")


# =====================================
# USER AUTHENTICATION API
# =====================================

@app.route("/auth/register", methods=["POST"])
def auth_register():

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "ok": False,
            "error": "Invalid request"
        }), 400

    username = data.get("username", "")
    password = data.get("password", "")

    if not isinstance(username, str) or not isinstance(password, str):
        return jsonify({
            "ok": False,
            "error": "Invalid credentials"
        }), 400

    result = register_user(username, password)

    return jsonify(result), 201 if result["ok"] else 400


@app.route("/auth/login", methods=["POST"])
def auth_login():

    data = request.get_json(silent=True)