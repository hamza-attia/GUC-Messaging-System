
async function updateDashboard() {
    try {
        const response = await fetch("/stats");

        if (!response.ok) {
            throw new Error("Could not load server statistics");
        }

        const stats = await response.json();

        document.getElementById("onlineUsers").textContent =
            stats.total_online_users;

        document.getElementById("websocketUsers").textContent =
            stats.online_websocket_users;

        document.getElementById("httpUsers").textContent =
            stats.online_http_users;

        document.getElementById("totalMessages").textContent =
            stats.total_stored_messages;

        document.getElementById("uptime").textContent =
            stats.uptime_seconds + " sec";

        document.getElementById("processingTime").textContent =
            stats.average_processing_time_ms + " ms";

    } catch (error) {
        console.error("Dashboard update failed:", error);
    }
}

// Update the dashboard immediately, then every 2 seconds.
updateDashboard();
setInterval(updateDashboard, 2000);
