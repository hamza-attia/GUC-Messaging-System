const socket = io({
    autoConnect: false,
    transports: ["websocket"],
    timeout: 20000,

    // Automatic reconnection settings
    reconnection: true,
    reconnectionAttempts: Infinity,
    reconnectionDelay: 1000,
    reconnectionDelayMax: 5000
});

const protocolInput = document.getElementById("protocol");
const usernameInput = document.getElementById("username");
const receiverInput = document.getElementById("receiver");
const messageInput = document.getElementById("message");

const connectButton = document.getElementById("connect-btn");
const disconnectButton = document.getElementById("disconnect-btn");
const sendButton = document.getElementById("send-btn");

const chatBox = document.getElementById("chat-box");
const statusText = document.getElementById("status");

let activeProtocol = null;
let connected = false;
let sessionToken = null;
let pollingTimer = null;
let pollingBusy = false;
let connecting = false;

// Prevent displaying the same message twice
const displayedMessages = new Set();

// Preserve message identity across manual retries
let pendingMessage = null;
let sendingMessage = false;


// =====================================
// UPDATE INTERFACE
// =====================================

function updateInterface() {

    usernameInput.disabled = connected || connecting;
    protocolInput.disabled = connected || connecting;

    connectButton.disabled = connected || connecting;
    disconnectButton.disabled = !(connected || connecting);

   sendButton.disabled = !connected || sendingMessage;
}


// =====================================
// DISPLAY MESSAGE
// =====================================

function displayMessage(data) {

    if (displayedMessages.has(data.id)) {
        return;
    }

    displayedMessages.add(data.id);

    const element = document.createElement("div");

    element.className = "message";

    if (data.sender !== usernameInput.value.trim()) {
        element.classList.add("received");
    }

    element.textContent =
        data.sender + " → " +
        data.receiver + ": " +
        data.message;

    chatBox.appendChild(element);

    chatBox.scrollTop = chatBox.scrollHeight;
}


// =====================================
// CONNECT
// =====================================

async function connectUser() {

    if (connected || connecting) return;

    const username = usernameInput.value.trim();

    if (!username) {
        alert("Enter your username!");
        return;
    }

    activeProtocol = protocolInput.value;
    connecting = true;

    displayedMessages.clear();
    chatBox.textContent = "";

    updateInterface();

    // WebSocket connection
    if (activeProtocol === "websocket") {

        statusText.textContent = "Connecting...";
        socket.connect();

    }

    // HTTP connection
    else {

        try {

            const response = await fetch("/http/register", {

                method: "POST",

                headers: {
                    "Content-Type": "application/json"
                },

                body: JSON.stringify({
                    username: username
                })
            });

            const data = await response.json();

            if (!data.ok) {
                throw new Error(data.error);
            }

            sessionToken = data.token;
            connected = true;

            statusText.textContent =
                "Online as " + username + " | HTTP";

            // Retrieve messages every second
            pollingTimer = setInterval(pollMessages, 1000);

            pollMessages();

        } catch (error) {

            alert(error.message);
            statusText.textContent = "Not connected";

        } finally {

            connecting = false;
            updateInterface();
        }
    }
}


// =====================================
// WEBSOCKET REGISTRATION
// =====================================

socket.on("connect", function() {

    socket.emit("register", {
        username: usernameInput.value.trim()
    }, function(response) {

        connecting = false;

        if (!response.ok) {
            alert(response.error);
            socket.disconnect();
            return;
        }

        connected = true;

        statusText.textContent =
            "Online as " + usernameInput.value.trim() + " | WebSocket";

        // Display previous and missed messages
        if (Array.isArray(response.messages)) {

            response.messages.forEach(displayMessage);

        }

        updateInterface();

    });

});


socket.on("connect_error", function (error) {

    console.log("WebSocket connection error:", error);

    connected = false;
    connecting = true;

    statusText.textContent =
        "Connection problem. Reconnecting...";

    updateInterface();

});


// =====================================
// HTTP POLLING
// =====================================
async function recoverHttpSession() {

    try {

        console.log("Attempting HTTP session recovery...");

        const response = await fetch("/http/register", {

            method: "POST",

            headers: {
                "Content-Type": "application/json"
            },

            body: JSON.stringify({
                username: usernameInput.value.trim()
            })

        });

        const data = await response.json();

        if (!response.ok || !data.ok) {
            throw new Error(data.error || "Session recovery failed");
        }

        // Replace the expired session token
        sessionToken = data.token;

        connected = true;

        statusText.textContent =
            "Online as " + usernameInput.value.trim() + " | HTTP";

        console.log("HTTP session recovered successfully");

        updateInterface();

        return true;

    } catch (error) {

        console.log("HTTP recovery failed:", error);

        connected = false;
        sessionToken = null;

        clearInterval(pollingTimer);
        pollingTimer = null;

        statusText.textContent = "HTTP session recovery failed";

        updateInterface();

        return false;
    }
}


async function pollMessages() {

    if (!connected || !sessionToken || pollingBusy) {
        return;
    }

    pollingBusy = true;

    const currentToken = sessionToken;

    const controller = new AbortController();

    const timeoutId = setTimeout(() => {
        controller.abort();
    }, 5000);

    try {

        const response = await fetch("/http/messages", {

            headers: {
                "X-Session-Token": currentToken
            },

            cache: "no-store",
            signal: controller.signal

        });

        // Session expired or server restarted
        if (response.status === 401) {

            await recoverHttpSession();

            return;
        }

        if (!response.ok) {
            throw new Error("HTTP polling failed: " + response.status);
        }

        const data = await response.json();

        // Ignore responses belonging to an old session
        if (currentToken !== sessionToken) {
            return;
        }

        if (!data.ok) {
            throw new Error(data.error || "Could not retrieve messages");
        }

        // Display messages without duplicates
        data.messages.forEach(displayMessage);

        // Restore online status after successful polling
        statusText.textContent =
            "Online as " + usernameInput.value.trim() + " | HTTP";

    } catch (error) {

        console.log("Polling failed:", error);

        statusText.textContent =
            "Connection lost. Reconnecting...";

    } finally {

        clearTimeout(timeoutId);

        pollingBusy = false;
    }
}



// =====================================
// SEND MESSAGE
// =====================================


 // =====================================
 // CREATE UNIQUE MESSAGE ID
 // =====================================

function createMessageId() {

    if (window.crypto && window.crypto.randomUUID) {
        return window.crypto.randomUUID();
    }

    return Date.now().toString(36) + "-" +
        Math.random().toString(36).substring(2);
}


// =====================================
// WEBSOCKET RETRY
// =====================================

async function sendWebSocketWithRetries(payload) {

    const maxAttempts = 3;

    for (let attempt = 1; attempt <= maxAttempts; attempt++) {

        try {

            const response = await new Promise((resolve, reject) => {

                socket.timeout(5000).emit(
                    "send_message",
                    payload,
                    function(error, response) {

                        if (error) {
                            reject(new Error("Acknowledgment timeout"));
                        } else {
                            resolve(response);
                        }
                    }
                );

            });

            return response;

        } catch (error) {

            console.log(
                "WebSocket attempt " + attempt + " failed:",
                error
            );

            if (attempt === maxAttempts) {
                throw error;
            }
        }
    }
}


// =====================================
// HTTP RETRY
// =====================================

async function sendHttpWithRetries(payload) {

    const maxAttempts = 3;

    for (let attempt = 1; attempt <= maxAttempts; attempt++) {

        const controller = new AbortController();

        const timeoutId = setTimeout(() => {
            controller.abort();
        }, 5000);

        try {

            const response = await fetch("/http/send", {

                method: "POST",

                headers: {
                    "Content-Type": "application/json"
                },

                body: JSON.stringify(payload),

                signal: controller.signal
            });

            const data = await response.json();

            if (!response.ok && response.status >= 500) {
                throw new Error("Server error: " + response.status);
            }

            return data;

        } catch (error) {

            console.log(
                "HTTP attempt " + attempt + " failed:",
                error
            );

            if (attempt === maxAttempts) {
                throw error;
            }

        } finally {

            clearTimeout(timeoutId);
        }
    }
}


// =====================================
// SEND MESSAGE WITH RETRIES
// =====================================


async function sendMessage() {

    if (!connected) {
        alert("Connect first!");
        return;
    }

    if (sendingMessage) {
        return;
    }

    const receiver = receiverInput.value.trim();
    const message = messageInput.value.trim();

    if (!receiver || !message) {
        alert("Fill in all fields!");
        return;
    }

    // Reuse the pending message ID if this is a retry.
    if (pendingMessage) {

        if (
            pendingMessage.receiver !== receiver ||
            pendingMessage.message !== message
        ) {
            alert(
                "You have an unconfirmed message. " +
                "Please retry that message first."
            );
            return;
        }

    } else {

        // Create a new message only when no message is pending.
        pendingMessage = {
            id: createMessageId(),
            receiver: receiver,
            message: message
        };
    }

    sendingMessage = true;
    updateInterface();

    const payload = {
        id: pendingMessage.id,
        receiver: pendingMessage.receiver,
        message: pendingMessage.message
    };

    try {

        let response;

        if (activeProtocol === "websocket") {

            response = await sendWebSocketWithRetries(payload);

        } else {

            payload.token = sessionToken;

            response = await sendHttpWithRetries(payload);
        }

        if (!response || !response.ok) {

            // Explicit rejection means the server did not accept it.
            pendingMessage = null;

            alert(
                response?.error || "Message was rejected"
            );

            return;
        }

        // Server confirmed successful storage.
        displayMessage(response.data);

        // Clear the pending message only after confirmation.
        pendingMessage = null;

        if (messageInput.value.trim() === message) {
            messageInput.value = "";
        }

    } catch (error) {

        console.log("Message sending failed:", error);

        // Keep pendingMessage so another click reuses its ID.
        alert(
            "Message could not be confirmed after 3 attempts. " +
            "Click Send again to retry the same message."
        );

    } finally {

        sendingMessage = false;
        updateInterface();
    }
}



// =====================================
// RECEIVE WEBSOCKET MESSAGE
// =====================================

socket.on("receive_message", displayMessage);




// =====================================
// DISCONNECT
// =====================================

async function disconnectUser() {

    if (activeProtocol === "websocket") {

        socket.disconnect();

    } else {

        clearInterval(pollingTimer);

        const token = sessionToken;

        sessionToken = null;
        connected = false;

        try {

            await fetch("/http/disconnect", {

                method: "POST",

                headers: {
                    "Content-Type": "application/json"
                },

                body: JSON.stringify({
                    token: token
                })
            });

        } catch (error) {

            console.log(error);
        }
    }

    connected = false;
    connecting = false;

    statusText.textContent = "Disconnected";

    updateInterface();
}


socket.on("disconnect", function (reason) {

    connected = false;

    if (reason === "io client disconnect") {

        connecting = false;
        statusText.textContent = "Disconnected";

    } else {

        connecting = true;
        statusText.textContent =
            "Connection lost. Reconnecting...";

        // Socket.IO does not automatically reconnect
        // after a server-initiated namespace disconnect.
        if (reason === "io server disconnect") {
            socket.connect();
        }
    }

    updateInterface();

});



// =====================================
// HTTP NETWORK CONNECTION DETECTION
// =====================================

window.addEventListener("offline", function() {

    // Ignore network events when using WebSocket
    if (activeProtocol === "websocket") {
        return;
    }

    if (activeProtocol === null) {
        return;
    }

    console.log("HTTP network connection lost");

    statusText.textContent =
        "Connection lost. Reconnecting...";

    updateInterface();

});


window.addEventListener("online", function() {

    // Ignore network events when using WebSocket
    if (activeProtocol === "websocket") {
        return;
    }

    if (activeProtocol === null) {
        return;
    }

    console.log("HTTP network connection restored");

    statusText.textContent =
        "Network restored. Recovering...";

    // Immediately attempt to retrieve missed messages
    pollMessages();

});


// =====================================
// BUTTON EVENTS
// =====================================

connectButton.addEventListener("click", connectUser);

disconnectButton.addEventListener("click", disconnectUser);

sendButton.addEventListener("click", sendMessage);

messageInput.addEventListener("keydown", function (event) {

    if (event.key === "Enter") {
        sendMessage();
    }
});

updateInterface();