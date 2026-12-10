
import time
from threading import Lock

# Record when the server starts
SERVER_START_TIME = time.time()

# Thread-safe statistics storage
stats_lock = Lock()

total_processed_messages = 0

protocol_counts = {
    "WebSocket": 0,
    "HTTP": 0
}

processing_times = []


def record_message(protocol, processing_time):
    """Record a successfully processed message."""

    global total_processed_messages

    with stats_lock:
        total_processed_messages += 1

        if protocol in protocol_counts:
            protocol_counts[protocol] += 1

        processing_times.append(processing_time)


def get_statistics(websocket_users, http_users, stored_messages):
    """Return the current server statistics."""

    with stats_lock:
        uptime = time.time() - SERVER_START_TIME

        average_processing_time = (
            sum(processing_times) / len(processing_times)
            if processing_times else 0
        )

        return {
            "uptime_seconds": round(uptime, 2),

            "online_websocket_users": len(websocket_users),

            "online_http_users": len(http_users),

            "total_online_users": (
                len(websocket_users) + len(http_users)
            ),

            "total_stored_messages": stored_messages,

            "total_processed_messages": total_processed_messages,

            "websocket_messages": protocol_counts["WebSocket"],

            "http_messages": protocol_counts["HTTP"],

            "average_processing_time_ms": round(
                average_processing_time * 1000, 2
            ),

            "average_throughput_per_second": round(
                total_processed_messages / uptime, 2
            ) if uptime > 0 else 0
        }
