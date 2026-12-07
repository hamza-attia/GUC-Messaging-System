
import time
import csv
import requests
import socketio

SERVER_URL = "http://127.0.0.1:5000"
NUMBER_OF_MESSAGES = 100

results = []


def calculate_results(protocol, times):
    total_time = sum(times)
    average_latency = (total_time / len(times)) * 1000
    throughput = len(times) / total_time

    return {
        "protocol": protocol,
        "messages_sent": len(times),
        "average_latency_ms": round(average_latency, 2),
        "minimum_latency_ms": round(min(times) * 1000, 2),
        "maximum_latency_ms": round(max(times) * 1000, 2),
        "throughput_messages_per_second": round(throughput, 2)
    }


def test_http():
    print("\nTesting HTTP...")

    session = requests.Session()

    registration = session.post(
        f"{SERVER_URL}/http/register",
        json={"username": "HTTP_Benchmark"}
    )

    registration.raise_for_status()
    token = registration.json()["token"]

    times = []

    for i in range(NUMBER_OF_MESSAGES):
        start = time.perf_counter()

        response = session.post(
            f"{SERVER_URL}/http/send",
            json={
                "token": token,
                "receiver": "Benchmark_Receiver",
                "message": f"HTTP test message {i + 1}"
            }
        )

        response.raise_for_status()

        if not response.json().get("ok"):
            raise RuntimeError(f"HTTP message {i + 1} failed")

        times.append(time.perf_counter() - start)

    session.post(
        f"{SERVER_URL}/http/disconnect",
        json={"token": token}
    )

    return calculate_results("HTTP", times)


def test_websocket():
    print("\nTesting WebSocket...")

    client = socketio.Client(
        reconnection=False,
        logger=False,
        engineio_logger=False
    )

    client.connect(SERVER_URL)

    try:
        registration = client.call(
            "register",
            {"username": "WS_Benchmark"},
            timeout=10
        )

        if not registration or not registration.get("ok"):
            raise RuntimeError("WebSocket registration failed")

        times = []

        for i in range(NUMBER_OF_MESSAGES):
            start = time.perf_counter()

            response = client.call(
                "send_message",
                {
                    "receiver": "Benchmark_Receiver",
                    "message": f"WebSocket test message {i + 1}"
                },
                timeout=10
            )

            if not response or not response.get("ok"):
                raise RuntimeError(f"WebSocket message {i + 1} failed")

            times.append(time.perf_counter() - start)

        return calculate_results("WebSocket", times)

    finally:
        client.disconnect()


def save_results():
    with open(
        "performance_results.csv",
        "w",
        newline=""
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=results[0].keys()
        )

        writer.writeheader()
        writer.writerows(results)


if __name__ == "__main__":

    try:
        results.append(test_http())
        results.append(test_websocket())

        print("\n========== PERFORMANCE RESULTS ==========")

        for result in results:
            print(result)

        save_results()

        print("\nResults saved to performance_results.csv")

    except Exception as error:
        print("\nPerformance test failed:", error)
