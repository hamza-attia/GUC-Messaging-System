from flask import Flask, render_template, request, jsonify
from flask_socketio import SocketIO
from threading import RLock
from uuid import uuid4
from datetime import datetime

from database import (
    initialize_database,
    save_message,
    get_user_messages,
    count_messages,
    get_message_by_id
)

app = Flask(__name__)

socketio = SocketIO(
    app,
    async_mode="threading",
    logger=True,
    engineio_logger=True
)

connected_users = {}
http_users = {}

lock = RLock()

# Initialize SQLite database
initialize_database()


@app.route("/")
def home():
    return render_template("index.html")


# =====================================
# SHARED MESSAGE HANDLING
# =====================================



def process_message(sender, receiver, message, message_id=None):

    if not sender or not receiver or not message:
        return {
            "ok": False,
            "status": "rejected",
            "error": "Invalid message"
        }

    with lock:

        # Reuse the ID supplied by the client.
        # Generate one only for older clients.
        if not message_id:
            message_id = str(uuid4())

        # Check whether this message was already stored.
        existing_message = get_message_by_id(message_id)

        if existing_message:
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

        print(f"{sender} -> {receiver}: {message}")

        print("Total stored messages:", count_messages())

        # Deliver to connected WebSocket users
        for username in {sender, receiver}:

            if username in connected_users:

                socketio.emit(
                    "receive_message",
                    message_data,
                    to=connected_users[username]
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

    username = data.get("username", "").strip()

    if not username:
        return {"ok": False, "error": "Enter a username"}

    with lock:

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

        print(username, "connected using WebSocket")

        # Retrieve previous and missed messages
        user_messages = get_user_messages(username)

        print("History messages retrieved:", len(user_messages))

        return {
            "ok": True,
            "messages": user_messages
        }


@socketio.on("send_message")
def handle_message(data):

    with lock:

        sender = next(
            (name for name, sid in connected_users.items()
             if sid == request.sid),
            None
        )

        receiver = data.get("receiver", "").strip()
        message = data.get("message", "").strip()
        message_id = data.get("id")

        return process_message(
          sender,
          receiver,
          message,
          message_id
)
        

        


@socketio.on("disconnect")
def handle_disconnect():

    with lock:

        for username, sid in list(connected_users.items()):

            if sid == request.sid:

                del connected_users[username]

                print(username, "disconnected")


# =====================================
# PROTOCOL 2: HTTP
# =====================================


@app.route("/http/register", methods=["POST"])
def http_register():

    data = request.get_json()

    username = data.get("username", "").strip()

    if not username:

        return jsonify({
            "ok": False,
            "error": "Enter a username"
        }), 400

    with lock:

        # Prevent registration if the username is connected
        # through WebSocket.
        if username in connected_users:

            return jsonify({
                "ok": False,
                "error": "Username already connected"
            }), 409

        # Reuse an existing HTTP session for this username.
        for token, existing_username in http_users.items():

            if existing_username == username:

                print(username, "reused existing HTTP session")

                return jsonify({
                    "ok": True,
                    "token": token
                })

        # Create a new session only if one does not exist.
        token = str(uuid4())

        http_users[token] = username

        print(username, "connected using HTTP")

        return jsonify({
            "ok": True,
            "token": token
        })



@app.route("/http/send", methods=["POST"])
def http_send():

    data = request.get_json()

    token = data.get("token")

    with lock:

        sender = http_users.get(token)

        receiver = data.get("receiver", "").strip()
        message = data.get("message", "").strip()
        message_id = data.get("id")

        result = process_message(
            sender, 
            receiver, 
            message,
            message_id
            )

        return jsonify(result)


@app.route("/http/messages", methods=["GET"])
def http_messages():

    token = request.headers.get("X-Session-Token")

    with lock:

        username = http_users.get(token)

        if not username:

            return jsonify({
                "ok": False,
                "error": "Invalid session"
            }), 401

        # Retrieve messages from SQLite
        user_messages = get_user_messages(username)

        return jsonify({
            "ok": True,
            "messages": user_messages
        })


@app.route("/http/disconnect", methods=["POST"])
def http_disconnect():

    data = request.get_json()

    token = data.get("token")

    with lock:

        username = http_users.pop(token, None)

        if username:

            print(username, "disconnected from HTTP")

    return jsonify({"ok": True})


# =====================================
# RUN SERVER
# =====================================

if __name__ == "__main__":

    socketio.run(
        app,
        host="0.0.0.0",
        port=5000
    )