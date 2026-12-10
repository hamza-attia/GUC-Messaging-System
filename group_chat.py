"""
Group chat feature (Student 3).

Adds group conversations on top of the existing server, over BOTH
application-layer protocols the app already supports:

    WebSocket events                 HTTP endpoints
    ----------------                 --------------
    create_group                     POST /http/groups/create
    add_group_member                 POST /http/groups/add_member
    send_group_message               POST /http/groups/send
    get_groups                       GET  /http/groups

Server -> client WebSocket events:
    receive_group_message   a new message in one of the user's groups
    group_update            the user was added to a group, or a group changed

How delivery works:
    1. Every group message is saved in SQLite first (group_messages table),
       so nothing is lost if a member is offline or the server restarts.
    2. Then it is pushed instantly to every member who is online via WebSocket.
    3. Members on HTTP receive it on their next poll of GET /http/groups.
    4. A member who was offline gets the full history (including the
       messages they missed) from get_groups as soon as they reconnect.

Only members of a group can send to it or read its messages.

app.py only needs:
    from group_chat import register_group_chat
    register_group_chat(app, socketio, connected_users, http_users, lock)
"""

from flask import request, jsonify
from auth_sessions import get_session_user
from auth import get_user_by_username
from uuid import uuid4
from datetime import datetime

from group_database import (
    initialize_group_tables,
    create_group,
    add_group_member,
    get_group,
    get_group_members,
    is_group_member,
    get_user_groups,
    save_group_message,
    get_group_messages,
    count_group_messages
)

MAX_GROUP_NAME_LENGTH = 50


def register_group_chat(app, socketio, connected_users, http_users, lock, websocket_sessions=None):
    """
    Attach all group chat handlers to the existing Flask app and SocketIO
    server. It reuses app.py's user dictionaries and lock, so a user is
    identified exactly the same way as in one-to-one chat:
        connected_users: username -> WebSocket session id (sid)
        http_users:      HTTP session token -> username
    """

    initialize_group_tables()

    # =====================================
    # HELPERS
    # =====================================

    def now():
        return datetime.now().isoformat()

    def socket_username():
        """Username of the WebSocket client that sent the current event."""
        username = get_session_user((websocket_sessions or {}).get(request.sid))
        return username if username and connected_users.get(username) == request.sid else None

    def parse_members(raw_members):
        """Accept a list or a comma-separated string of usernames."""

        if isinstance(raw_members, str):
            raw_members = raw_members.split(",")

        if not isinstance(raw_members, list):
            return []

        members = []

        for name in raw_members:
            name = str(name).strip()

            if name and name not in members:
                members.append(name)

        return members

    def group_summary(group_id):
        """Everything a client needs to show one group."""

        group = get_group(group_id)

        return {
            "id": group["id"],
            "name": group["name"],
            "creator": group["creator"],
            "members": get_group_members(group_id),
            "messages": get_group_messages(group_id)
        }

    def push_to_online_members(group_id, event, payload):
        """Send a WebSocket event to every member that is online now."""

        for username in get_group_members(group_id):

            if username in connected_users and get_session_user((websocket_sessions or {}).get(connected_users[username])) == username:
                socketio.emit(event, payload, to=connected_users[username])

    # =====================================
    # SHARED LOGIC (used by both protocols)
    # =====================================

    def process_create_group(creator, name, raw_members):

        if not creator:
            return {"ok": False, "error": "Not connected"}

        name = (name or "").strip()

        if not name:
            return {"ok": False, "error": "Enter a group name"}

        if len(name) > MAX_GROUP_NAME_LENGTH:
            return {"ok": False, "error": "Group name is too long"}

        # The creator is always a member of their own group
        members = [creator] + [
            m for m in parse_members(raw_members) if m != creator
        ]

        if any(not get_user_by_username(m) for m in members):
            return {"ok": False, "error": "Member does not exist"}

        with lock:

            group_data = {
                "id": str(uuid4()),
                "name": name,
                "creator": creator,
                "created_at": now()
            }

            create_group(group_data, members)

            summary = group_summary(group_data["id"])

            print(f"[GROUP] {creator} created '{name}' with {members}")

            # Online members see the new group immediately
            push_to_online_members(group_data["id"], "group_update", summary)

            return {"ok": True, "group": summary}

    def process_add_member(requester, group_id, new_member):

        if not requester:
            return {"ok": False, "error": "Not connected"}

        new_member = (new_member or "").strip()

        if not group_id or not new_member:
            return {"ok": False, "error": "Choose a group and a username"}

        if not get_user_by_username(new_member):
            return {"ok": False, "error": "Member does not exist"}

        with lock:

            group = get_group(group_id)

            if not group:
                return {"ok": False, "error": "Group not found"}

            # Only the creator of the group can add participants
            if group["creator"] != requester:
                return {
                    "ok": False,
                    "error": "Only the group creator can add members"
                }

            if not add_group_member(group_id, new_member, now()):
                return {"ok": False, "error": "User is already a member"}

            summary = group_summary(group_id)

            print(f"[GROUP] {requester} added {new_member} "
                  f"to '{group['name']}'")

            # Old and new members get the updated member list.
            # The new member also receives the group's full history.
            push_to_online_members(group_id, "group_update", summary)

            return {"ok": True, "group": summary}

    def process_group_message(sender, group_id, message):

        if not sender:
            return {"ok": False, "error": "Not connected"}

        message = (message or "").strip()

        if not group_id or not message:
            return {"ok": False, "error": "Invalid message"}

        with lock:

            if not get_group(group_id):
                return {"ok": False, "error": "Group not found"}

            if not is_group_member(group_id, sender):
                return {
                    "ok": False,
                    "error": "You are not a member of this group"
                }

            message_data = {
                "id": str(uuid4()),
                "group_id": group_id,
                "sender": sender,
                "message": message,
                "timestamp": now()
            }

            # 1) Store first, so offline members can get it later
            save_group_message(message_data)

            print(f"[GROUP] {sender} -> group {group_id}: {message}")
            print("Total stored group messages:", count_group_messages())

            # 2) Deliver instantly to every online WebSocket member
            push_to_online_members(
                group_id, "receive_group_message", message_data
            )

            return {"ok": True, "data": message_data}

    def process_get_groups(username):

        if not username:
            return {"ok": False, "error": "Not connected"}

        with lock:

            groups = [
                group_summary(group["id"])
                for group in get_user_groups(username)
            ]

            return {"ok": True, "groups": groups}

    # =====================================
    # PROTOCOL 1: WEBSOCKET
    # =====================================

    @socketio.on("create_group")
    def ws_create_group(data):
        data = data or {}
        return process_create_group(
            socket_username(), data.get("name"), data.get("members", [])
        )

    @socketio.on("add_group_member")
    def ws_add_group_member(data):
        data = data or {}
        return process_add_member(
            socket_username(), data.get("group_id"), data.get("username")
        )

    @socketio.on("send_group_message")
    def ws_send_group_message(data):
        data = data or {}
        return process_group_message(
            socket_username(), data.get("group_id"), data.get("message")
        )

    @socketio.on("get_groups")
    def ws_get_groups(data=None):
        # Called right after a client registers, so it receives every
        # group message it missed while it was offline
        return process_get_groups(socket_username())

    # =====================================
    # PROTOCOL 2: HTTP
    # =====================================

    def http_username(token):
        username = get_session_user(token)
        return username if username and http_users.get(token) == username else None

    def http_reply(result):
        """Turn a result dict into a JSON response with a fitting status."""

        if result["ok"]:
            return jsonify(result)

        error = result["error"]

        if error == "Not connected":
            status = 401
        elif error.startswith("You are not a member") or \
                error.startswith("Only the group creator"):
            status = 403
        elif error == "Group not found":
            status = 404
        else:
            status = 400

        return jsonify(result), status

    @app.route("/http/groups/create", methods=["POST"])
    def http_create_group():
        data = request.get_json(silent=True) or {}
        username = http_username(data.get("token"))
        return http_reply(process_create_group(
            username, data.get("name"), data.get("members", [])
        ))

    @app.route("/http/groups/add_member", methods=["POST"])
    def http_add_group_member():
        data = request.get_json(silent=True) or {}
        username = http_username(data.get("token"))
        return http_reply(process_add_member(
            username, data.get("group_id"), data.get("username")
        ))

    @app.route("/http/groups/send", methods=["POST"])
    def http_send_group_message():
        data = request.get_json(silent=True) or {}
        username = http_username(data.get("token"))
        return http_reply(process_group_message(
            username, data.get("group_id"), data.get("message")
        ))

    @app.route("/http/groups", methods=["GET"])
    def http_get_groups():
        # Same header as /http/messages, polled every second by HTTP clients
        token = request.headers.get("X-Session-Token")
        return http_reply(process_get_groups(http_username(token)))
