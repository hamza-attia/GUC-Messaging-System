"""
Automated tests for the group chat feature (Student 3 checklist).

Run from the project folder:
    python -m pytest tests/ -v

Each test uses its own temporary SQLite file, so the real messenger.db
is never touched. Clients are simulated with Flask-SocketIO's test client
(WebSocket) and Flask's test client (HTTP).
"""

import importlib
import os
import sys
import tempfile
from pathlib import Path

import pytest

# Make the project folder importable
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import database  # noqa: E402

# Point the database at a temp file BEFORE app.py creates its tables
database.DATABASE_NAME = Path(tempfile.mkdtemp()) / "import.db"

import app as app_module  # noqa: E402
import group_database  # noqa: E402


# =====================================
# FIXTURES AND HELPERS
# =====================================

@pytest.fixture(autouse=True)
def fresh_server(tmp_path, monkeypatch):
    """Empty database and no connected users before every test."""

    monkeypatch.setattr(database, "DATABASE_NAME", tmp_path / "test.db")

    database.initialize_database()
    group_database.initialize_group_tables()

    app_module.connected_users.clear()
    app_module.http_users.clear()

    yield


def ws_user(username):
    """Connect a WebSocket client and register it."""

    client = app_module.socketio.test_client(app_module.app)
    ack = client.emit("register", {"username": username}, callback=True)

    assert ack["ok"], ack
    client.get_received()  # ignore anything sent during connect

    return client


def http_user(username):
    """Register an HTTP client. Returns (flask_test_client, token)."""

    client = app_module.app.test_client()
    response = client.post("/http/register", json={"username": username})

    assert response.status_code == 200
    return client, response.get_json()["token"]


def events(client, name):
    """Payloads of every event `name` the client received since last call."""

    return [
        event["args"][0]
        for event in client.get_received()
        if event["name"] == name
    ]


def create_group(client, name, members):
    ack = client.emit(
        "create_group", {"name": name, "members": members}, callback=True
    )
    assert ack["ok"], ack
    return ack["group"]


# =====================================
# CHECKLIST TESTS
# =====================================

def test_create_group_with_three_users():

    alice, bob, carol = ws_user("alice"), ws_user("bob"), ws_user("carol")

    group = create_group(alice, "Team", ["bob", "carol"])

    assert group["name"] == "Team"
    assert group["creator"] == "alice"
    assert group["members"] == ["alice", "bob", "carol"]

    # Bob and Carol are told about the new group immediately
    assert events(bob, "group_update")[0]["id"] == group["id"]
    assert events(carol, "group_update")[0]["id"] == group["id"]


def test_creator_adds_member_to_existing_group():

    alice, bob, dave = ws_user("alice"), ws_user("bob"), ws_user("dave")

    group = create_group(alice, "Team", ["bob"])

    ack = alice.emit(
        "add_group_member",
        {"group_id": group["id"], "username": "dave"},
        callback=True
    )

    assert ack["ok"]
    assert "dave" in ack["group"]["members"]
    assert events(dave, "group_update")[-1]["id"] == group["id"]

    # Adding the same person twice is rejected
    again = alice.emit(
        "add_group_member",
        {"group_id": group["id"], "username": "dave"},
        callback=True
    )
    assert not again["ok"]


def test_only_creator_can_add_members():

    alice, bob = ws_user("alice"), ws_user("bob")

    group = create_group(alice, "Team", ["bob"])

    ack = bob.emit(
        "add_group_member",
        {"group_id": group["id"], "username": "eve"},
        callback=True
    )

    assert not ack["ok"]
    assert "creator" in ack["error"]


def test_message_from_a_reaches_b_and_c():

    alice, bob, carol = ws_user("alice"), ws_user("bob"), ws_user("carol")
    outsider = ws_user("dave")

    group = create_group(alice, "Team", ["bob", "carol"])

    for client in (alice, bob, carol, outsider):
        client.get_received()

    ack = alice.emit(
        "send_group_message",
        {"group_id": group["id"], "message": "Hello team"},
        callback=True
    )
    assert ack["ok"]

    for client in (alice, bob, carol):
        received = events(client, "receive_group_message")
        assert len(received) == 1                       # exactly once
        assert received[0]["message"] == "Hello team"
        assert received[0]["group_id"] == group["id"]   # correct group

    # A non-member gets nothing
    assert events(outsider, "receive_group_message") == []


def test_non_member_cannot_read_or_send():

    alice, outsider = ws_user("alice"), ws_user("dave")

    group = create_group(alice, "Secret", [])
    alice.emit(
        "send_group_message",
        {"group_id": group["id"], "message": "private"},
        callback=True
    )

    # Not in the outsider's group list, so they never see the history
    groups = outsider.emit("get_groups", {}, callback=True)["groups"]
    assert groups == []

    # Cannot send to it over WebSocket ...
    ack = outsider.emit(
        "send_group_message",
        {"group_id": group["id"], "message": "let me in"},
        callback=True
    )
    assert not ack["ok"]

    # ... or over HTTP
    client, token = http_user("mallory")
    response = client.post("/http/groups/send", json={
        "token": token, "group_id": group["id"], "message": "hi"
    })
    assert response.status_code == 403


def test_disconnected_member_receives_missed_message():

    alice, bob, carol = ws_user("alice"), ws_user("bob"), ws_user("carol")

    group = create_group(alice, "Team", ["bob", "carol"])

    carol.disconnect()

    alice.emit(
        "send_group_message",
        {"group_id": group["id"], "message": "sent while carol was away"},
        callback=True
    )

    # Carol reconnects and loads her groups (what groups.js does)
    carol = ws_user("carol")
    groups = carol.emit("get_groups", {}, callback=True)["groups"]

    messages = [m["message"] for m in groups[0]["messages"]]
    assert messages == ["sent while carol was away"]


def test_group_messages_survive_server_restart():

    alice = ws_user("alice")
    group = create_group(alice, "Team", ["bob"])

    alice.emit(
        "send_group_message",
        {"group_id": group["id"], "message": "still here?"},
        callback=True
    )
    alice.disconnect()

    # Restart: re-run app.py from scratch (new Flask app, empty memory)
    importlib.reload(app_module)

    bob = ws_user("bob")
    groups = bob.emit("get_groups", {}, callback=True)["groups"]

    assert groups[0]["name"] == "Team"
    assert groups[0]["messages"][0]["message"] == "still here?"


def test_messages_stay_in_their_own_group():

    alice = ws_user("alice")

    team = create_group(alice, "Team", ["bob"])
    family = create_group(alice, "Family", ["carol"])

    for group, text in ((team, "for team"), (family, "for family")):
        alice.emit(
            "send_group_message",
            {"group_id": group["id"], "message": text},
            callback=True
        )

    assert [m["message"] for m in
            group_database.get_group_messages(team["id"])] == ["for team"]
    assert [m["message"] for m in
            group_database.get_group_messages(family["id"])] == ["for family"]


def test_group_chat_works_across_http_and_websocket():

    # Alice uses HTTP, Bob uses WebSocket
    alice, token = http_user("alice")
    bob = ws_user("bob")

    response = alice.post("/http/groups/create", json={
        "token": token, "name": "Mixed", "members": ["bob"]
    })
    group = response.get_json()["group"]

    # HTTP -> WebSocket: Bob gets it instantly
    alice.post("/http/groups/send", json={
        "token": token, "group_id": group["id"], "message": "from http"
    })
    pushed = events(bob, "receive_group_message")
    assert [m["message"] for m in pushed] == ["from http"]

    # WebSocket -> HTTP: Alice sees it on her next poll
    bob.emit(
        "send_group_message",
        {"group_id": group["id"], "message": "from websocket"},
        callback=True
    )
    poll = alice.get("/http/groups", headers={"X-Session-Token": token})
    messages = [m["message"] for m in poll.get_json()["groups"][0]["messages"]]

    assert messages == ["from http", "from websocket"]


def test_http_rejects_invalid_session():

    client = app_module.app.test_client()

    response = client.get("/http/groups", headers={"X-Session-Token": "bad"})

    assert response.status_code == 401
