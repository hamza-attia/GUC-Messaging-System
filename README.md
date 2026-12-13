# Real-Time Client–Server Messaging System

**Course:** CSEN 503  
**Team members:**
- Hamza Ahmed
- Hammad Ashraf
- Farha Tamer
- Rofaida Sherif

## Project Overview

This project implements a real-time messaging application using a client–server architecture. A laptop runs the Flask server, and users connect to it through a browser on devices connected to the same Wi-Fi network.

The server handles user sessions and messages, stores message history in SQLite, and delivers messages to connected clients. The application supports two messaging approaches: HTTP polling and WebSocket communication.

## Technologies

- Python and Flask
- Flask-SocketIO / Socket.IO
- SQLite
- HTML, CSS, and JavaScript
- Browser-based client interface

## Main Features

- User registration and login.
- Password hashing and session handling.
- One-to-one messaging.
- Persistent message storage and message history.
- Group creation and group messaging.
- HTTP polling for periodically checking incoming messages.
- WebSocket communication for event-based, two-way messaging.
- Reliability mechanisms including unique message IDs, duplicate prevention, server acknowledgments, client retries, and connection recovery.
- Server-side statistics and performance measurements.

## Architecture

- `app.py` — Flask application, routes, message processing, and communication handlers.
- `auth.py` and `auth_sessions.py` — authentication and session-related functionality.
- `database.py` — SQLite operations for one-to-one messages.
- `group_chat.py` and `group_database.py` — group messaging logic and storage.
- `static/` — client-side JavaScript and CSS.
- `templates/` — HTML pages.
- `stats.py` — statistics and monitoring functionality.
- `performance_test.py` and `performance_results.csv` — performance test code and recorded results.

## Communication Protocols

### HTTP Polling

The client periodically sends HTTP requests to ask the server whether new messages are available. In this project, the client polling interval is configured to one second. Each poll is a separate request/response exchange. A message may be received on the next poll.

### WebSocket

The client establishes a persistent connection with the server. The client and server exchange events over that connection, and the server can push incoming messages without waiting for the next polling request. The client includes reconnection handling for dropped connections.

### Main Difference

HTTP polling repeatedly asks the server for updates. WebSocket keeps a connection open so both sides can exchange events over the established connection.

## Running the Project

### Requirements

Install Python 3 on the computer that will run the server. The project uses Flask and Flask-SocketIO. Install the dependencies required by the source code in your environment.

If the repository contains a `requirements.txt` file, install dependencies with:

```bash
pip install -r requirements.txt
```

If there is no `requirements.txt`, install the packages imported by the project source files. Do not assume the optional command above will work until that file exists.

### Start the Server

From the project folder, run:

```bash
python app.py
```

If your Windows installation uses the Python launcher, you can also try:

```bash
py app.py
```

The server must listen on an address reachable by the client devices. For phone testing, connect the laptop and phones to the same Wi-Fi network and open the server using the laptop's local network IP address and the configured port.

**Note:** The exact host, port, and dependency list should be confirmed from the current server configuration before the final demo. Do not use `127.0.0.1` on a phone; that address refers to the phone itself.

## Performance Results

The supplied `performance_results.csv` records a benchmark of 100 HTTP messages and 100 WebSocket messages:

| Metric | HTTP | WebSocket |
|---|---:|---:|
| Average recorded latency | 8.01 ms | 50.86 ms |
| Recorded throughput | 124.84 messages/s | 19.66 messages/s |
| Recorded latency range | 4.58–26.29 ms | 45.52–89.68 ms |

These values describe the supplied benchmark run only. The benchmark script uses `127.0.0.1` (localhost), so these measurements should not be presented as phone-to-laptop Wi-Fi performance or as proof that one protocol is always faster.

## Repository

GitHub: https://github.com/hamza-attia/GUC-Messaging-System

## Notes

- Keep this README and the project report PDF in the repository.
- Confirm that the run instructions, host, port, and dependencies match the exact version being submitted.
- For evaluation, demonstrate both protocols, message delivery, offline recovery, duplicate prevention, and group messaging.
