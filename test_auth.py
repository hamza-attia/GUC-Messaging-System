
from auth import (
    initialize_users_table,
    register_user,
    get_user_by_username,
    verify_user
)

from uuid import uuid4


initialize_users_table()

username = "TestUser_" + uuid4().hex[:8]
password = "Test1234"


# TEST 1: Successful registration

result = register_user(username, password)

assert result["ok"] is True

print("Test 1 PASSED: Registration successful")


# TEST 2: Duplicate username

result = register_user(username, password)

assert result["ok"] is False

print("Test 2 PASSED: Duplicate username rejected")


# TEST 3: Empty username

result = register_user("", password)

assert result["ok"] is False

print("Test 3 PASSED: Empty username rejected")


# TEST 4: Short password

result = register_user("AnotherUser", "123")

assert result["ok"] is False

print("Test 4 PASSED: Short password rejected")


# TEST 5: Password hashing

user = get_user_by_username(username)

assert user["password_hash"] != password

print("Test 5 PASSED: Password is hashed")


# TEST 6: Correct password

assert verify_user(username, password) is True

print("Test 6 PASSED: Correct password accepted")


# TEST 7: Incorrect password

assert verify_user(username, "WrongPassword") is False

print("Test 7 PASSED: Incorrect password rejected")


# TEST 8: Unregistered user

assert verify_user(
    "Missing_" + uuid4().hex[:8],
    password
) is False

print("Test 8 PASSED: Unregistered user rejected")


print("\nALL AUTHENTICATION TESTS PASSED")
