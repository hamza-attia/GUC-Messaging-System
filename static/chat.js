const socket = io({
    autoConnect: false,
    transports: ["websocket"],
    timeout: 60000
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


// =====================================
// UPDATE INTERFACE
// =====================================

function updateInterface() {

    usernameInput.disabled = connected || connecting;
    protocolInput.disabled = connected || connecting;

    connectButton.disabled = connected || connecting;
    disconnectButton.disabled = !connected;

    sendButton.disabled = !connected;

    // Group chat buttons (defined in groups.js)
    if (typeof updateGroupInterface === "function") updateGroupInterface();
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

            // Load groups + start group polling (groups.js)
            if (typeof onUserConnected === "function") onUserConnected();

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

        // Load groups + missed group messages (groups.js)
        if (typeof onUserConnected === "function") onUserConnected();

        updateInterface();

    });

});


socket.on("connect_error", function (error) {

    console.log("WebSocket error:", error);

    socket.disconnect();

    connecting = false;
    connected = false;

    statusText.textContent =
        "Connection failed: " + error.message;

    updateInterface();

    alert("WebSocket error: " + error.message);
});


// =====================================
// HTTP POLLING
// =====================================

async function pollMessages() {

    if (!connected || !sessionToken || pollingBusy) return;

    pollingBusy = true;

    const currentToken = sessionToken;

    try {

        const response = await fetch("/http/messages", {

            headers: {
                "X-Session-Token": currentToken
            },

            cache: "no-store"
        });

        const data = await response.json();

        if (currentToken !== sessionToken) return;

        if (data.ok) {
            data.messages.forEach(displayMessage);
        }

    } catch (error) {

        console.log("Polling failed:", error);

    } finally {

        pollingBusy = false;
    }
}


// =====================================
// SEND MESSAGE
// =====================================

async function sendMessage() {

    if (!connected) {
        alert("Connect first!");
        return;
    }

    const receiver = receiverInput.value.trim();
    const message = messageInput.value.trim();

    if (!receiver || !message) {
        alert("Fill in all fields!");
        return;
    }

    // Send using WebSocket
    if (activeProtocol === "websocket") {

        socket.emit("send_message", {

            receiver: receiver,
            message: message

        }, function (response) {

            if (!response.ok) {
                alert(response.error);
                return;
            }

            if (messageInput.value.trim() === message) {
                messageInput.value = "";
            }
        });
    }

    // Send using HTTP
    else {

        try {

            const response = await fetch("/http/send", {

                method: "POST",

                headers: {
                    "Content-Type": "application/json"
                },

                body: JSON.stringify({

                    token: sessionToken,
                    receiver: receiver,
                    message: message
                })
            });

            const data = await response.json();

            if (!data.ok) {
                alert(data.error);
                return;
            }

            displayMessage(data.data);

            if (messageInput.value.trim() === message) {
                messageInput.value = "";
            }

        } catch (error) {

            alert("Could not send message");
        }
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


socket.on("disconnect", function () {

    connected = false;
    connecting = false;

    statusText.textContent = "Disconnected";

    updateInterface();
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