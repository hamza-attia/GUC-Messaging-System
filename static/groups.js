// =====================================
// GROUP CHAT (Student 3)
// =====================================
//
// Loaded after chat.js and reuses its variables:
//   socket, activeProtocol, connected, sessionToken, usernameInput
//
// chat.js calls two hooks defined here:
//   onUserConnected()       right after the user connects (either protocol)
//   updateGroupInterface()  whenever the connection state changes
//
// WebSocket: group messages arrive instantly ("receive_group_message").
// HTTP:      GET /http/groups is polled every second.
// Both:      all groups + full history are loaded on (re)connect, so
//            messages sent while the user was offline appear immediately.

const groupNameInput = document.getElementById("group-name");
const groupMembersInput = document.getElementById("group-members");
const createGroupButton = document.getElementById("create-group-btn");

const groupSelect = document.getElementById("group-select");
const groupInfo = document.getElementById("group-info");

const newMemberInput = document.getElementById("new-member");
const addMemberButton = document.getElementById("add-member-btn");

const groupChatBox = document.getElementById("group-chat-box");
const groupMessageInput = document.getElementById("group-message");
const groupSendButton = document.getElementById("group-send-btn");

// group id -> { id, name, creator, members }
const groups = new Map();

// group id -> list of messages (in arrival order)
const groupMessages = new Map();

// group id -> number of unread messages
const groupUnreadCounts = new Map();

// Message ids already shown, so a message is never displayed twice
// (it can arrive both from a push and from a history reload)
const displayedGroupMessages = new Set();

let selectedGroupId = "";
let groupPollingTimer = null;
let groupPollingBusy = false;


function myUsername() {
    return usernameInput.value.trim();
}


// =====================================
// UPDATE INTERFACE
// =====================================

function updateGroupInterface() {

    const selected = groups.get(selectedGroupId);

    createGroupButton.disabled = !connected;
    groupSendButton.disabled = !connected || !selected;

    // Only the creator of the selected group can add members
    addMemberButton.disabled =
        !connected || !selected || selected.creator !== myUsername();

    // Stop HTTP polling as soon as the user disconnects
    if (!connected && groupPollingTimer) {
        clearInterval(groupPollingTimer);
        groupPollingTimer = null;
    }
}


function renderGroupSelect() {

    groupSelect.textContent = "";

    if (groups.size === 0) {

        const option = document.createElement("option");
        option.value = "";
        option.textContent = "No groups yet";
        groupSelect.appendChild(option);

        return;
    }

    groups.forEach(function (group) {

        const option = document.createElement("option");
        const unread = groupUnreadCounts.get(group.id) || 0;

        option.value = group.id;
        option.textContent =
            group.name + (unread > 0 ? " (" + unread + " new)" : "");

        groupSelect.appendChild(option);
    });

    groupSelect.value = selectedGroupId;
}


function renderGroupInfo() {

    const group = groups.get(selectedGroupId);

    groupInfo.textContent = group
        ? "Members: " + group.members.join(", ") +
          " | Created by " + group.creator
        : "";
}


function createGroupMessageElement(data) {

    const element = document.createElement("div");

    element.className = "message";

    if (data.sender !== myUsername()) {
        element.classList.add("received");
    }

    element.textContent = data.sender + ": " + data.message;

    return element;
}


// Redraw the whole chat log of the selected group
function renderGroupChat() {

    groupChatBox.textContent = "";

    (groupMessages.get(selectedGroupId) || []).forEach(function (data) {
        groupChatBox.appendChild(createGroupMessageElement(data));
    });

    groupChatBox.scrollTop = groupChatBox.scrollHeight;
}


function selectGroup(groupId) {

    selectedGroupId = groupId;
    groupUnreadCounts.set(groupId, 0);

    renderGroupSelect();
    renderGroupInfo();
    renderGroupChat();
    updateGroupInterface();
}


// =====================================
// STORE INCOMING DATA
// =====================================

function addGroupMessage(data) {

    if (displayedGroupMessages.has(data.id)) {
        return;
    }

    displayedGroupMessages.add(data.id);

    if (!groupMessages.has(data.group_id)) {
        groupMessages.set(data.group_id, []);
    }

    groupMessages.get(data.group_id).push(data);

    if (data.group_id === selectedGroupId) {

        groupChatBox.appendChild(createGroupMessageElement(data));
        groupChatBox.scrollTop = groupChatBox.scrollHeight;

    } else {

        groupUnreadCounts.set(
            data.group_id,
            (groupUnreadCounts.get(data.group_id) || 0) + 1
        );

        renderGroupSelect();
    }
}


// A group summary = { id, name, creator, members, messages }
function applyGroupSummary(summary) {

    const oldGroup = groups.get(summary.id);

    // HTTP polling sends every group each second, so only redraw
    // the group list when something actually changed
    const changed = !oldGroup ||
        oldGroup.members.join(",") !== summary.members.join(",");

    groups.set(summary.id, {
        id: summary.id,
        name: summary.name,
        creator: summary.creator,
        members: summary.members
    });

    if (!selectedGroupId) {
        selectedGroupId = summary.id;
    }

    (summary.messages || []).forEach(addGroupMessage);

    if (changed) {
        renderGroupSelect();
        renderGroupInfo();
        updateGroupInterface();
    }
}


function resetGroups() {

    groups.clear();
    groupMessages.clear();
    groupUnreadCounts.clear();
    displayedGroupMessages.clear();

    selectedGroupId = "";

    renderGroupSelect();
    renderGroupInfo();
    renderGroupChat();
}


// =====================================
// LOAD GROUPS + HISTORY
// =====================================

async function loadGroups() {

    if (!connected) return;

    // WebSocket: ask the server directly
    if (activeProtocol === "websocket") {

        socket.emit("get_groups", {}, function (response) {

            if (response && response.ok) {
                response.groups.forEach(applyGroupSummary);
            }
        });

        return;
    }

    // HTTP: one GET request (also used for polling)
    if (!sessionToken || groupPollingBusy) return;

    groupPollingBusy = true;

    const currentToken = sessionToken;

    try {

        const response = await fetch("/http/groups", {

            headers: {
                "X-Session-Token": currentToken
            },

            cache: "no-store"
        });

        const data = await response.json();

        if (currentToken !== sessionToken) return;

        if (data.ok) {
            data.groups.forEach(applyGroupSummary);
        }

    } catch (error) {

        console.log("Group polling failed:", error);

    } finally {

        groupPollingBusy = false;
    }
}


// Called by chat.js right after a successful connect
function onUserConnected() {

    resetGroups();

    loadGroups();

    if (activeProtocol === "http") {

        clearInterval(groupPollingTimer);
        groupPollingTimer = setInterval(loadGroups, 1000);
    }

    updateGroupInterface();
}


// =====================================
// SEND REQUESTS (both protocols)
// =====================================

// Sends one group request over the active protocol.
// WebSocket uses an event with an acknowledgement callback;
// HTTP uses a POST request with the session token in the body.
function sendGroupRequest(eventName, httpPath, payload) {

    if (activeProtocol === "websocket") {

        return new Promise(function (resolve) {
            socket.emit(eventName, payload, resolve);
        });
    }

    return fetch(httpPath, {

        method: "POST",

        headers: {
            "Content-Type": "application/json"
        },

        body: JSON.stringify(
            Object.assign({ token: sessionToken }, payload)
        )

    }).then(function (response) {
        return response.json();
    });
}


async function createGroup() {

    const name = groupNameInput.value.trim();

    if (!name) {
        alert("Enter a group name!");
        return;
    }

    const members = groupMembersInput.value
        .split(",")
        .map(function (member) { return member.trim(); })
        .filter(function (member) { return member; });

    try {

        const response = await sendGroupRequest(
            "create_group",
            "/http/groups/create",
            { name: name, members: members }
        );

        if (!response.ok) {
            alert(response.error);
            return;
        }

        applyGroupSummary(response.group);
        selectGroup(response.group.id);

        groupNameInput.value = "";
        groupMembersInput.value = "";

    } catch (error) {

        alert("Could not create group");
    }
}


async function addMember() {

    const username = newMemberInput.value.trim();

    if (!selectedGroupId || !username) {
        alert("Choose a group and enter a username!");
        return;
    }

    try {

        const response = await sendGroupRequest(
            "add_group_member",
            "/http/groups/add_member",
            { group_id: selectedGroupId, username: username }
        );

        if (!response.ok) {
            alert(response.error);
            return;
        }

        applyGroupSummary(response.group);
        newMemberInput.value = "";

    } catch (error) {

        alert("Could not add member");
    }
}


async function sendGroupMessage() {

    if (!connected || !selectedGroupId) {
        alert("Connect and choose a group first!");
        return;
    }

    const message = groupMessageInput.value.trim();

    if (!message) return;

    try {

        const response = await sendGroupRequest(
            "send_group_message",
            "/http/groups/send",
            { group_id: selectedGroupId, message: message }
        );

        if (!response.ok) {
            alert(response.error);
            return;
        }

        // Show our own message right away (duplicates are ignored)
        addGroupMessage(response.data);

        if (groupMessageInput.value.trim() === message) {
            groupMessageInput.value = "";
        }

    } catch (error) {

        alert("Could not send group message");
    }
}


// =====================================
// RECEIVE WEBSOCKET PUSHES
// =====================================

socket.on("receive_group_message", addGroupMessage);

// Sent when we are added to a group or a group's members change
socket.on("group_update", applyGroupSummary);


// =====================================
// BUTTON EVENTS
// =====================================

createGroupButton.addEventListener("click", createGroup);

addMemberButton.addEventListener("click", addMember);

groupSendButton.addEventListener("click", sendGroupMessage);

groupSelect.addEventListener("change", function () {
    selectGroup(groupSelect.value);
});

groupMessageInput.addEventListener("keydown", function (event) {

    if (event.key === "Enter") {
        sendGroupMessage();
    }
});

updateGroupInterface();
