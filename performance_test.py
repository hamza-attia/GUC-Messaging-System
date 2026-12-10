
import time
import csv
import uuid
import requests
import socketio

SERVER_URL = "http://127.0.0.1:5000"
NUMBER_OF_MESSAGES = 100
PASSWORD = "Benchmark2026!"
RUN_ID = uuid.uuid4().hex[:8]

HTTP_USER = "HTTP_" + RUN_ID
WS_USER = "WS_" + RUN_ID
RECEIVER = "Receiver_" + RUN_ID

results = []


def post(path, data):
    response = requests.post(
        SERVER_URL + path,
        json=data,
        timeout=10
    )

    result = response.json()

    if not response.ok or not result.get("ok"):
        raise RuntimeError(f"{path}: {result}")

    return result


def register_account(username):
    post("/auth/register", {
        "username": username,
        "password": PASSWORD
    })


def login(username):
    result = post("/auth/login", {
        "username": username,
        "password": PASSWORD
    })

    return result["token"]


def calculate_results(protocol, times):
    total_time = sum(times)

    return {
        "protocol": protocol,
        "messages_sent": len(times),
        "average_latency_ms": round(
            total_time / len(times) * 1000, 2
        ),
        "minimum_latency_ms": round(min(times) * 1000, 2),
        "maximum_latency_ms": round(max(times) * 1000, 2),
        "throughput_messages_per_second": round(
            len(times) / total_time, 2
        )
    }


def test_http():
    print("\nTesting HTTP...")

    token = login(HTTP_USER)
    post("/http/register", {"token": token})

    session = requests.Session()
    times = []

    try:
        for i in range(NUMBER_OF_MESSAGES):
            payload = {
                "token": token,
                "receiver": RECEIVER,
                "message": f"Benchmark message {i + 1}",
                "id": str(uuid.uuid4())
            }

            start = time.perf_counter()

            response = session.post(
                SERVER_URL + "/http/send",
                json=payload,
                timeout=10
            )

            response.raise_for_status()

            if not response.json().get("ok"):
                raise RuntimeError(response.json())

            times.append(time.perf_counter() - start)

        return calculate_results("HTTP", times)

    finally:
        session.close()
        post("/http/disconnect", {"token": token})
        post("/auth/logout", {"token": token})


def test_websocket():
    print("\nTesting WebSocket...")

    token = login(WS_USER)

    client = socketio.Client(
        reconnection=False,
        logger=False,
        engineio_logger=False
    )

    times = []

    try:
        client.connect(
            SERVER_URL,
            transports=["websocket"]
        )

        registration = client.call(
            "register",
            {"token": token},
            timeout=10
        )

        if not registration.get("ok"):
            raise RuntimeError(registration)

        for i in range(NUMBER_OF_MESSAGES):
            payload = {
                "receiver": RECEIVER,
                "message": f"Benchmark message {i + 1}",
                "id": str(uuid.uuid4())
            }

            start = time.perf_counter()

            response = client.call(
                "send_message",
                payload,
                timeout=10
            )

            if not response.get("ok"):
                raise RuntimeError(response)

            times.append(time.perf_counter() - start)

        return calculate_results("WebSocket", times)

    finally:
        if client.connected:
            client.disconnect()

        post("/auth/logout", {"token": token})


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
        register_account(HTTP_USER)
        register_account(WS_USER)
        register_account(RECEIVER)

        results.append(test_http())
        results.append(test_websocket())

        print("\n========== PERFORMANCE RESULTS ==========")

        for result in results:
            print(result)

        save_results()

        print("\nResults saved to performance_results.csv")

    except Exception as error:
        print("\nPerformance test failed:", error)
        raise
