
import time
from stats import record_message, get_statistics


def test_statistics():
    # Record two example messages
    record_message("HTTP", 0.05)
    record_message("WebSocket", 0.10)

    # Get the statistics
    stats = get_statistics(
        websocket_users=["user1"],
        http_users=["user2"],
        stored_messages=2
    )

    # Check the results
    assert stats["total_online_users"] == 2
    assert stats["online_websocket_users"] == 1
    assert stats["online_http_users"] == 1
    assert stats["total_stored_messages"] == 2
    assert stats["total_processed_messages"] == 2
    assert stats["http_messages"] == 1
    assert stats["websocket_messages"] == 1
    assert stats["average_processing_time_ms"] == 75.0

    print("All statistics tests passed!")


if __name__ == "__main__":
    test_statistics()
