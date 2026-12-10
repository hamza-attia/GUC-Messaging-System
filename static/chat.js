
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
const passwordInput = document.getElementById("password");
const receiverInput = document.getElementById("receiver");
const messageInput = document.getElementById("message");

const registerButton = document.getElementById("register-btn");
const loginButton = document.getElementById("login-btn");
const logoutButton = document.getElementById("logout-btn");

const connectButton = document.getElementById("connect-btn");
const disconnectButton = document.getElementById("disconnect-btn");
const sendButton = document.getElementById("send-btn");

const chatBox = document.getElementById("chat-box");
const statusText = document.getElementById("status");

let activeProtocol = null;
let authenticatedUser = null;
let sessionToken = null;

let connected = false;
let connecting = false;
let authBusy = false;

let pollingTimer = null;
let pollingBusy = false;
let connectionVersion = 0;

const displayedMessages = new Set();
const conversations = new Map();
const unreadCounts = new Map();
let activePartner = "";
const authScreen = document.getElementById("auth-screen");
const messagingScreen = document.getElementById("messaging-screen");
const accountName = document.getElementById("account-name");
const conversationList = document.getElementById("conversation-list");
const chatTitle = document.getElementById("chat-title");
const openChatButton = document.getElementById("open-chat-btn");

// Preserve message identity across manual retries
let pendingMessage = null;
let sendingMessage = false;


// =====================================
// UPDATE INTERFACE
// =====================================

function updateInterface() {

    const loggedIn = Boolean(sessionToken);
    authScreen.hidden = loggedIn;
    messagingScreen.hidden = !loggedIn;
    accountName.textContent = loggedIn ? "Welcome, " + authenticatedUser : "";

    usernameInput.disabled = loggedIn || authBusy;
    passwordInput.disabled = loggedIn || authBusy;

    registerButton.disabled = loggedIn || authBusy;
    loginButton.disabled = loggedIn || authBusy;

    logoutButton.disabled =
        !loggedIn || authBusy || connecting;

    protocolInput.disabled =
        !loggedIn || connected || connecting || authBusy;

    connectButton.disabled =
        !loggedIn || connected || connecting || authBusy;

    disconnectButton.disabled = !(connected || connecting) || authBusy;

    receiverInput.disabled = !connected || authBusy;
    openChatButton.disabled = !connected || authBusy;
    messageInput.disabled = !connected || authBusy || !activePartner;
    sendButton.disabled = !connected || authBusy || !activePartner || sendingMessage;
    updateConversationList();

    // Group chat buttons (defined in groups.js)
    if (typeof updateGroupInterface === "function") updateGroupInterface();
}


// =====================================
// HTTP API HELPER
// =====================================

async function postJSON(url, body) {

    const response = await fetch(url, {

        method: "POST",

        headers: {
            "Content-Type": "application/json"
        },

        body: JSON.stringify(body)
    });

    return await response.json();
}


// =====================================
// REGISTER ACCOUNT
// =====================================

async function registerAccount() {

    if (sessionToken || authBusy) return;

    const username = usernameInput.value.trim();
    const password = passwordInput.value;

    if (!username || !password) {
        alert("Enter your username and password");
        return;
    }

    authBusy = true;
    updateInterface();

    try {

        const data = await postJSON("/auth/register", {
            username: username,
            password: password
        });

        if (!data.ok) {
            throw new Error(data.error);
        }

        alert("Account created successfully. You can now log in.");

        statusText.textContent = "Account registered";

    } catch (error) {

        alert(error.message);

    } finally {

        authBusy = false;
        updateInterface();
    }
}


// =====================================
// LOGIN
// =====================================

async function loginAccount() {

    if (sessionToken || authBusy) return;

    const username = usernameInput.value.trim();
    const password = passwordInput.value;

    if (!username || !password) {
        alert("Enter your username and password");
        return;
    }

    authBusy = true;
    updateInterface();

    try {

        const data = await postJSON("/auth/login", {
            username: username,
            password: password
        });

        if (!data.ok) {
            throw new Error(data.error);
        }

        sessionToken = data.token;
        authenticatedUser = data.username;

        usernameInput.value = authenticatedUser;
        passwordInput.value = "";

        statusText.textContent =
            "Logged in as " + authenticatedUser;

        clearConversations();

    } catch (error) {

        alert(error.message);

    } finally {

        authBusy = false;
        updateInterface();
    }
}


// =====================================
// DISPLAY MESSAGE
// =====================================

function displayMessage(data, historical = false) {
    if (!sessionToken || !data || !data.id) return;
    if (data.sender !== authenticatedUser && data.receiver !== authenticatedUser) return;
    if (displayedMessages.has(data.id)) return;
    displayedMessages.add(data.id);
    const partner = data.sender === authenticatedUser ? data.receiver : data.sender;
    if (!conversations.has(partner)) conversations.set(partner, []);
    conversations.get(partner).push(data);
    if (!historical && data.sender !== authenticatedUser && partner !== activePartner) {
        unreadCounts.set(partner, (unreadCounts.get(partner) || 0) + 1);
    }
    updateConversationList();
    if (partner === activePartner) renderConversation();
}

function updateConversationList() {
    conversationList.textContent = "";
    for (const username of conversations.keys()) {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "conversation-item";
        button.disabled = !connected || authBusy;
        if (username === activePartner) button.classList.add("active");
        const name = document.createElement("span");
        name.className = "conversation-name";
        name.textContent = username;
        button.appendChild(name);
        const unread = unreadCounts.get(username) || 0;
        if (unread > 0) {
            const badge = document.createElement("span");
            badge.className = "unread-badge";
            badge.textContent = unread;
            button.appendChild(badge);
        }
        button.addEventListener("click", () => openConversation(username));
        conversationList.appendChild(button);
    }
}

function openConversation(username) {
    username = username.trim();
    if (!connected || authBusy || !username) return;
    if (activePartner !== username) messageInput.value = "";
    activePartner = username;
    receiverInput.value = username;
    if (!conversations.has(username)) conversations.set(username, []);
    unreadCounts.set(username, 0);
    renderConversation();
    updateInterface();
    messageInput.focus();
}

function renderConversation() {
    chatBox.textContent = "";
    chatTitle.textContent = activePartner ? "Chat with " + activePartner : "Select a conversation";
    const messages = [...(conversations.get(activePartner) || [])];
    messages.sort((a,b) => String(a.timestamp || "").localeCompare(String(b.timestamp || "")));
    if (!messages.length) {
        const empty = document.createElement("div");
        empty.className = "empty-state";
        empty.textContent = activePartner ? "No messages yet. Start the conversation!" : "Select a chat or enter a recipient username.";
        chatBox.appendChild(empty);
        return;
    }
    messages.forEach(data => {
        const element = document.createElement("div");
        element.className = "message";
        if (data.sender !== authenticatedUser) element.classList.add("received");
        element.textContent = data.message;
        const time = document.createElement("span");
        time.className = "message-time";
        const date = new Date(data.timestamp);
        time.textContent = data.timestamp && !Number.isNaN(date.getTime()) ? date.toLocaleTimeString([], {hour: "2-digit", minute: "2-digit"}) : "";
        element.appendChild(time);
        chatBox.appendChild(element);
    });
    chatBox.scrollTop = chatBox.scrollHeight;
}

function clearConversations() {
    pendingMessage = null;
    displayedMessages.clear();
    conversations.clear();
    unreadCounts.clear();
    activePartner = "";
    receiverInput.value = "";
    messageInput.value = "";
    updateConversationList();
    renderConversation();
}


// =====================================
// EXPIRED SESSION
// =====================================

function resetAuthentication() {

    connectionVersion++;

    clearInterval(pollingTimer);
    pollingTimer = null;

    sessionToken = null;
    authenticatedUser = null;

    connected = false;
    connecting = false;
    activeProtocol = null;

    socket.disconnect();

    clearConversations();

    passwordInput.value = "";
    messageInput.value = "";
    receiverInput.value = "";

    statusText.textContent = "Not logged in";

    updateInterface();
}


function handleSessionError(error) {

    const message = String(error || "").toLowerCase();

    if (message.includes("invalid or expired session") ||
        message.includes("invalid session")) {

        resetAuthentication();

        alert("Your session is no longer valid. Please log in again.");

        return true;
    }

    return false;
}


// =====================================
// CONNECT
// =====================================

async function connectUser() {

    if (connected || connecting || authBusy) return;

    if (!sessionToken) {
        alert("Log in first!");
        return;
    }

    activeProtocol = protocolInput.value;

    connecting = true;

    const version = ++connectionVersion;

    statusText.textContent = "Connecting...";

    updateInterface();

    // WebSocket connection
    if (activeProtocol === "websocket") {

        socket.connect();

    }

    // HTTP connection
    else {

        try {

            const data = await postJSON("/http/register", {
                token: sessionToken
            });

            if (version !== connectionVersion) return;

            if (!data.ok) {
                throw new Error(data.error);
            }

            connected = true;

            statusText.textContent =
                "Online as " + authenticatedUser + " | HTTP";

            clearInterval(pollingTimer);

            pollingTimer = setInterval(pollMessages, 1000);

            pollMessages();

            // Load groups + start group polling (groups.js)
            if (typeof onUserConnected === "function") onUserConnected();

        } catch (error) {

            if (version !== connectionVersion) return;

            if (!handleSessionError(error.message)) {

                alert(error.message);

                statusText.textContent =
                    "Connection failed";
            }

        } finally {

            if (version === connectionVersion) {

                connecting = false;
                updateInterface();
            }
        }
    }
}


// =====================================
// WEBSOCKET REGISTRATION
// =====================================

socket.on("connect", function () {

    if (!sessionToken || activeProtocol !== "websocket") {

        socket.disconnect();
        return;
    }

    const version = connectionVersion;

    connecting = true;
    updateInterface();

    socket.timeout(10000).emit("register", {

        token: sessionToken

    }, function (error, response) {

        if (version !== connectionVersion) return;

        connecting = false;

        if (error || !response || !response.ok) {

            const reason = error
                ? "Registration timed out"
                : response?.error || "Registration failed";

            if (!handleSessionError(reason)) {

                socket.disconnect();
                alert(reason);
            }

            updateInterface();
            return;
        }

        connected = true;

        statusText.textContent =
            "Online as " + authenticatedUser + " | WebSocket";

        if (Array.isArray(response.messages)) {

            response.messages.forEach(data => displayMessage(data, true));
        }

        // Load groups + missed group messages (groups.js)
        if (typeof onUserConnected === "function") onUserConnected();

        updateInterface();
    });
});


socket.on("connect_error", function (error) {

    console.log("WebSocket connection error:", error);

    if (!sessionToken || activeProtocol !== "websocket") return;

    connected = false;
    connecting = socket.active;

    statusText.textContent =
        connecting
            ? "Reconnecting..."
            : "Connection failed: " + error.message;

    updateInterface();
});


// =====================================
// HTTP POLLING
// =====================================
async function pollMessages() {
    if (!connected || activeProtocol !== "http" || !sessionToken || pollingBusy) return;
    pollingBusy = true;
    const token = sessionToken, version = connectionVersion;
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 5000);
    try {
        let response = await fetch("/http/messages", {headers:{"X-Session-Token":token}, cache:"no-store", signal:controller.signal});
        if (version !== connectionVersion || token !== sessionToken) return;
        if (response.status === 401) {
            const recovery = await postJSON("/http/register", {token});
            if (version !== connectionVersion || token !== sessionToken) return;
            if (!recovery.ok) { if (!handleSessionError(recovery.error)) throw new Error(recovery.error); }
            return;
        }
        if (!response.ok) throw new Error("Polling failed");
        const data = await response.json();
        if (version !== connectionVersion || token !== sessionToken) return;
        if (!data.ok) { handleSessionError(data.error); return; }
        data.messages.forEach(m => displayMessage(m, false));
        statusText.textContent = "Online as " + authenticatedUser + " | HTTP";
    } catch (error) {
        if (version === connectionVersion) statusText.textContent = "Connection lost. Reconnecting...";
    } finally { clearTimeout(timer); pollingBusy = false; }
}

function createMessageId() {
    return window.crypto?.randomUUID?.() || Date.now().toString(36) + "-" + Math.random().toString(36).slice(2);
}

async function sendMessage() {
    if (!connected || !sessionToken || authBusy || sendingMessage) return;
    const receiver = activePartner, message = messageInput.value.trim();
    if (!receiver || !message) return;
    if (pendingMessage && (pendingMessage.receiver !== receiver || pendingMessage.message !== message)) {
        alert("Retry your unconfirmed message first."); return;
    }
    if (!pendingMessage) pendingMessage = {id:createMessageId(), receiver, message};
    const payload = {...pendingMessage}, token = sessionToken, version = connectionVersion, protocol = activeProtocol;
    sendingMessage = true; updateInterface();
    try {
        for (let attempt = 1; attempt <= 3; attempt++) {
            if (version !== connectionVersion || token !== sessionToken) return;
            let response;
            try {
                if (protocol === "websocket") {
                    response = await new Promise((resolve,reject) => socket.timeout(5000).emit("send_message", payload, (err,data) => err ? reject(err) : resolve(data)));
                } else {
                    const controller = new AbortController();
                    const timer = setTimeout(() => controller.abort(), 5000);
                    try {
                        const res = await fetch("/http/send", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({...payload,token}), signal:controller.signal});
                        if (res.status >= 500) throw new Error("Server error");
                        response = await res.json();
                    } finally { clearTimeout(timer); }
                }
                if (!response) throw new Error("Missing acknowledgment");
            } catch (error) { if (attempt === 3) throw error; continue; }
            if (version !== connectionVersion || token !== sessionToken) return;
            if (!response.ok) { pendingMessage = null; if (!handleSessionError(response.error)) alert(response.error || "Message rejected"); return; }
            displayMessage(response.data);
            pendingMessage = null;
            if (activePartner === receiver && messageInput.value.trim() === message) messageInput.value = "";
            return;
        }
    } catch (error) {
        if (version === connectionVersion) alert("Delivery unconfirmed. Click Send again to retry the same message.");
    } finally { sendingMessage = false; updateInterface(); }
}

// =====================================
// RECEIVE WEBSOCKET MESSAGE
// =====================================

socket.on("receive_message", function (data) {

    if (sessionToken && activeProtocol === "websocket") {

        displayMessage(data);
    }
});


// =====================================
// DISCONNECT
// =====================================

async function disconnectUser() {

    connectionVersion++;

    const protocol = activeProtocol;
    const token = sessionToken;

    connected = false;
    connecting = true;
    activeProtocol = null;

    clearInterval(pollingTimer);
    pollingTimer = null;

    updateInterface();

    if (protocol === "websocket") {

        socket.disconnect();

    } else if (protocol === "http" && token) {

        try {

            await postJSON("/http/disconnect", {
                token: token
            });

        } catch (error) {

            console.log("Disconnect failed:", error);
        }
    }

    connecting = false;

    statusText.textContent = sessionToken
        ? "Logged in as " + authenticatedUser + " | Disconnected"
        : "Not logged in";

    updateInterface();
}


socket.on("disconnect", function(reason) {
    if (activeProtocol !== "websocket" || !sessionToken) return;
    connected = false;
    connecting = socket.active || reason === "io server disconnect";
    statusText.textContent = connecting ? "Reconnecting..." : "Disconnected";
    if (reason === "io server disconnect") socket.connect();
    updateInterface();
});
window.addEventListener("offline", () => { if (activeProtocol === "http") statusText.textContent = "Connection lost. Reconnecting..."; });
window.addEventListener("online", () => { if (activeProtocol === "http") pollMessages(); });

// =====================================
// LOGOUT
// =====================================

async function logoutAccount() {

    if (!sessionToken || authBusy) return;

    authBusy = true;
    updateInterface();

    const token = sessionToken;

    try {

        await disconnectUser();

        const data = await postJSON("/auth/logout", {
            token: token
        });

        if (!data.ok &&
            data.error !== "Invalid session") {

            throw new Error(data.error);
        }

        resetAuthentication();

        alert("Logged out successfully");

    } catch (error) {

        alert("Logout could not be confirmed. Please try again.");

    } finally {

        authBusy = false;
        updateInterface();
    }
}


// =====================================
// BUTTON EVENTS
// =====================================

registerButton.addEventListener("click", registerAccount);

loginButton.addEventListener("click", loginAccount);

logoutButton.addEventListener("click", logoutAccount);

connectButton.addEventListener("click", connectUser);

disconnectButton.addEventListener("click", disconnectUser);

sendButton.addEventListener("click", sendMessage);

messageInput.addEventListener("keydown", function (event) {

    if (event.key === "Enter") {
        sendMessage();
    }
});

openChatButton.addEventListener("click", function () {
    const username = receiverInput.value.trim();
    if (!username) { alert("Enter a recipient username"); return; }
    openConversation(username);
});
receiverInput.addEventListener("keydown", function (event) {
    if (event.key === "Enter") openChatButton.click();
});
passwordInput.addEventListener("keydown", function (event) {
    if (event.key === "Enter" && !loginButton.disabled) loginAccount();
});
renderConversation();
updateInterface();
