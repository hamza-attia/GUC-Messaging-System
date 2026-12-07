
import tempfile
from pathlib import Path

import database

# Use a temporary database, not your real messenger.db
with tempfile.TemporaryDirectory() as temp_dir:

    database.DATABASE_NAME = (
        Path(temp_dir) / "test_messenger.db"
    )

    # Import the application after setting the temporary database
    import app as messenger_app

    database.initialize_database()

    client = messenger_app.app.test_client()

    # Register a test HTTP user
    registration = client.post(
        "/http/register",
        json={"username": "RetryTester"}
    )

    assert registration.status_code == 200

    token = registration.get_json()["token"]

    # Use exactly the same ID for both requests
    payload = {
        "id": "retry-test-123",
        "token": token,
        "receiver": "User B",
        "message": "Testing duplicate retries"
    }

    # First attempt
    first = client.post("/http/send", json=payload)
    first_data = first.get_json()

    # Second attempt with the SAME ID
    second = client.post("/http/send", json=payload)
    second_data = second.get_json()

    total = database.count_messages()

    print("First attempt:", first_data["status"])
    print("Second attempt:", second_data["status"])
    print("First message ID:", first_data["message_id"])
    print("Second message ID:", second_data["message_id"])
    print("Total stored messages:", total)

    # Verify results
    assert first_data["status"] == "stored"
    assert second_data["status"] == "already_stored"
    assert first_data["message_id"] == second_data["message_id"]
    assert total == 1

    print("\nSUCCESS: Duplicate retry prevention works!")
