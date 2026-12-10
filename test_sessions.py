
from uuid import uuid4

from auth import (
    initialize_users_table,
    register_user
)

from auth_sessions import (
    login_user,
    logout_user,
    get_session_user,
    sessions,
    session_lock
)


initialize_users_table()

username = "SessionTest_" + uuid4().hex[:8]
password = "Test1234"

assert register_user(username, password)["ok"]


# TEST 1: Successful login

result = login_user(username, password)

assert result["ok"] is True

token = result["token"]

print("Test 1 PASSED: Login successful")


# TEST 2: Incorrect password

result = login_user(username, "WrongPassword")

assert result["ok"] is False

print("Test 2 PASSED: Incorrect password rejected")


# TEST 3: Unregistered username

result = login_user(
    "Missing_" + uuid4().hex[:8],
    password
)

assert result["ok"] is False

print("Test 3 PASSED: Unknown user rejected")


# TEST 4: Valid session token

assert get_session_user(token) == username

print("Test 4 PASSED: Session token validated")


# TEST 5: Invalid session token

assert get_session_user("fake_token") is None

print("Test 5 PASSED: Invalid token rejected")


# TEST 6: Successful logout

result = logout_user(token)

assert result["ok"] is True

print("Test 6 PASSED: Logout successful")


# TEST 7: Token cannot be reused after logout

assert get_session_user(token) is None

print("Test 7 PASSED: Logged-out token rejected")


# TEST 8: Expired session

result = login_user(username, password)

expired_token = result["token"]

with session_lock:

    sessions[expired_token]["expires_at"] = 0

assert get_session_user(expired_token) is None

print("Test 8 PASSED: Expired session rejected")


# TEST 9: Unique session tokens

first = login_user(username, password)
second = login_user(username, password)

assert first["token"] != second["token"]

logout_user(first["token"])
logout_user(second["token"])

print("Test 9 PASSED: Unique tokens generated")


print("\nALL SESSION TESTS PASSED")
