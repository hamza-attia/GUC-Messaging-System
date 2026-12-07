
import secrets
import time

from threading import RLock
from auth import verify_user


# =====================================
# SESSION STORAGE
# =====================================

sessions = {}

session_lock = RLock()

SESSION_DURATION = 3600


# =====================================
# LOGIN
# =====================================

def login_user(username, password):

    username = username.strip()

    if not verify_user(username, password):

        return {
            "ok": False,
            "error": "Invalid username or password"
        }

    token = secrets.token_urlsafe(32)

    with session_lock:

        sessions[token] = {
            "username": username,
            "expires_at": time.time() + SESSION_DURATION
        }

    return {
        "ok": True,
        "username": username,
        "token": token
    }


# =====================================
# VALIDATE SESSION
# =====================================

def get_session_user(token):

    if not isinstance(token, str) or not token:
        return None

    with session_lock:

        session = sessions.get(token)

        if session is None:
            return None

        if time.time() >= session["expires_at"]:

            del sessions[token]

            return None

        return session["username"]


# =====================================
# LOGOUT
# =====================================

def logout_user(token):

    if not isinstance(token, str) or not token:

        return {
            "ok": False,
            "error": "Invalid session"
        }

    with session_lock:

        session = sessions.pop(token, None)

        if session is None:

            return {
                "ok": False,
                "error": "Invalid session"
            }

    return {
        "ok": True,
        "message": "Logged out successfully"
    }
