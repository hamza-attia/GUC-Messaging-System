import os
from group_chat import register_group_chat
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
register_group_chat(app, socketio, connected_users, http_users, lock, websocket_sessions)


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

    result = login_user(username, password)

    return jsonify(result), 200 if result["ok"] else 401


@app.route("/auth/logout", methods=["POST"])
def auth_logout():

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "ok": False,
            "error": "Invalid request"
        }), 400

    token = data.get("token")

    result = logout_user(token)

    return jsonify(result), 200 if result["ok"] else 401


# =====================================
# SHARED MESSAGE HANDLING
# =====================================

def process_message(sender, receiver, message, protocol, message_id=None):

    if not sender or not receiver or not message:
        return {
            "ok": False,
            "status": "rejected",
            "error": "Invalid message"
        }

    if message_id is not None and (not isinstance(message_id, str) or len(message_id) > 128):
        return {"ok": False, "error": "Invalid message ID"}

    start_time = time.perf_counter()

    with lock:

        # Reuse the ID supplied by the client.
        # Generate one only for older clients.
        if not message_id:
            message_id = str(uuid4())

        # Check whether this message was already stored.
        existing_message = get_message_by_id(message_id)

        if existing_message:

            if any(existing_message.get(k) != v for k, v in (("sender", sender), ("receiver", receiver), ("message", message))):

                return {"ok": False, "error": "Message ID conflict"}
            return {
                "ok": True,
                "status": "already_stored",
                "message_id": message_id,
                "data": existing_message
            }

        message_data = {
            "id": message_id,
            "sender": sender,
            "receiver": receiver,
            "message": message,
            "timestamp": datetime.now().isoformat()
        }

        # Save message permanently in SQLite
        saved = save_message(message_data)

        if not saved:

            # Another request may have stored it first.
            existing_message = get_message_by_id(message_id)

            if existing_message:

                if any(existing_message.get(k) != v for k, v in (("sender", sender), ("receiver", receiver), ("message", message))):

                    return {"ok": False, "error": "Message ID conflict"}
                return {
                    "ok": True,
                    "status": "already_stored",
                    "message_id": message_id,
                    "data": existing_message
                }

            return {
                "ok": False,
                "status": "rejected",
                "message_id": message_id,
                "error": "Message could not be stored"
            }

        processing_time = time.perf_counter() - start_time
        record_message(protocol, processing_time)

        print(f"{sender} -> {receiver}: {message}")

        print("Total stored messages:", count_messages())

        # Deliver to authenticated WebSocket users
        for username in {sender, receiver}:

            sid = connected_users.get(username)

            if sid:

                token = websocket_sessions.get(sid)

                if get_session_user(token) == username:

                    socketio.emit(
                        "receive_message",
                        message_data,
                        to=sid
                    )

        return {
            "ok": True,
            "status": "stored",
            "message_id": message_id,
            "data": message_data
        }





# =====================================
# PROTOCOL 1: WEBSOCKET
# =====================================

@socketio.on("connect")
def handle_connect():

    print("WebSocket client connected:", request.sid)



@socketio.on("register")
def handle_register(data):

    if not isinstance(data, dict):
        return {"ok": False, "error": "Invalid request"}

    token = data.get("token")

    with lock:

        username = get_session_user(token)

        if not username:
            return {
                "ok": False,
                "error": "Invalid or expired session"
            }

        if username in http_users.values():
            return {
                "ok": False,
                "error": "Username already connected"
            }

        if username in connected_users:

            if connected_users[username] != request.sid:
                return {
                    "ok": False,
                    "error": "Username already connected"
                }

        for name, sid in list(connected_users.items()):

            if sid == request.sid:
                del connected_users[name]

        connected_users[username] = request.sid

        websocket_sessions[request.sid] = token

        print(username, "authenticated using WebSocket")

        user_messages = get_user_messages(username)

        return {
            "ok": True,
            "username": username,
            "messages": user_messages
        }



@socketio.on("send_message")
def handle_message(data):

    if not isinstance(data, dict):
        return {"ok": False, "error": "Invalid request"}

    with lock:

        token = websocket_sessions.get(request.sid)

        sender = get_session_user(token)

        if not sender:
            return {
                "ok": False,
                "error": "Invalid or expired session"
            }

        if connected_users.get(sender) != request.sid:
            return {
                "ok": False,
                "error": "Unauthorized connection"
            }

        receiver = data.get("receiver", "")
        message = data.get("message", "")

        if not isinstance(receiver, str) or not isinstance(message, str):
            return {"ok": False, "error": "Invalid message"}

        receiver = receiver.strip()
        message = message.strip()

        if not get_user_by_username(receiver):
            return {
                "ok": False,
                "error": "Receiver does not exist"
            }

        return process_message(sender, receiver, message, "WebSocket", data.get("id"))



@socketio.on("disconnect")
def handle_disconnect():

    with lock:

        websocket_sessions.pop(request.sid, None)

        for username, sid in list(connected_users.items()):

            if sid == request.sid:

                del connected_users[username]

                print(username, "disconnected")


# =====================================
# PROTOCOL 2: HTTP
# =====================================


@app.route("/http/register", methods=["POST"])
def http_register():

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "ok": False,
            "error": "Invalid request"
        }), 400

    token = data.get("token")

    with lock:

        username = get_session_user(token)

        if not username:
            return jsonify({
                "ok": False,
                "error": "Invalid or expired session"
            }), 401

        if username in connected_users:
            return jsonify({
                "ok": False,
                "error": "Username already connected"
            }), 409

        for old_token, name in list(http_users.items()):

            if name == username and old_token != token:

                if get_session_user(old_token) is None:
                    del http_users[old_token]

                else:
                    return jsonify({
                        "ok": False,
                        "error": "Username already connected"
                    }), 409

        http_users[token] = username

        print(username, "authenticated using HTTP")

        return jsonify({
            "ok": True,
            "username": username,
            "token": token
        })




@app.route("/http/send", methods=["POST"])
def http_send():

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "ok": False,
            "error": "Invalid request"
        }), 400

    token = data.get("token")

    with lock:

        sender = get_session_user(token)

        if not sender or http_users.get(token) != sender:
            return jsonify({
                "ok": False,
                "error": "Invalid or expired session"
            }), 401

        receiver = data.get("receiver", "")
        message = data.get("message", "")

        if not isinstance(receiver, str) or not isinstance(message, str):
            return jsonify({
                "ok": False,
                "error": "Invalid message"
            }), 400

        receiver = receiver.strip()
        message = message.strip()

        if not get_user_by_username(receiver):
            return jsonify({
                "ok": False,
                "error": "Receiver does not exist"
            }), 404

        result = process_message(sender, receiver, message, "HTTP", data.get("id"))

        return jsonify(result)



@app.route("/http/messages", methods=["GET"])
def http_messages():

    token = request.headers.get("X-Session-Token")

    with lock:

        username = get_session_user(token)

        if not username or http_users.get(token) != username:
            return jsonify({
                "ok": False,
                "error": "Invalid or expired session"
            }), 401

        user_messages = get_user_messages(username)

        return jsonify({
            "ok": True,
            "messages": user_messages
        })



@app.route("/http/disconnect", methods=["POST"])
def http_disconnect():

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "ok": False,
            "error": "Invalid request"
        }), 400

    token = data.get("token")

    if not isinstance(token, str):
        return jsonify({
            "ok": False,
            "error": "Invalid token"
        }), 400

    with lock:

        username = http_users.pop(token, None)

        if username:
            print(username, "disconnected from HTTP")

    return jsonify({"ok": True})

# =====================================
# SERVER STATISTICS DASHBOARD
# =====================================

@app.route("/dashboard")
def dashboard():
    return render_template("dashboard.html")


@app.route("/stats")
def server_stats():
    with lock:
        stats = get_statistics(
            websocket_users=connected_users,
            http_users=http_users,
            stored_messages=count_messages()
        )

    return jsonify(stats)
# =====================================
# RUN SERVER
# =====================================

if __name__ == "__main__":

    socketio.run(
        app,
        host="0.0.0.0",
        port=5000
    )