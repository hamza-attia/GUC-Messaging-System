
import tempfile
from pathlib import Path
import uuid

import database


# Use a temporary database so your real messages
# are not changed by this test.
with tempfile.TemporaryDirectory() as temp_dir:

    database.DATABASE_NAME = (
        Path(temp_dir) / "test_messenger.db"
    )

    database.initialize_database()

    # Create one test message
    test_message = {
        "id": str(uuid.uuid4()),
        "sender": "Alice",
        "receiver": "Bob",
        "message": "Hello Bob!",
        "timestamp": "2026-12-07T12:00:00"
    }

    # First insertion
    first_result = database.save_message(test_message)

    # Second insertion using the SAME ID
    second_result = database.save_message(test_message)

    # Count messages in the test database
    total = database.count_messages()

    print("First insertion:", first_result)
    print("Second insertion:", second_result)
    print("Total messages stored:", total)

    # Verify expected results
    assert first_result is True
    assert second_result is False
    assert total == 1

    print("\nSUCCESS: Duplicate prevention works!")
