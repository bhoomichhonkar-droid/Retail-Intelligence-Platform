
// Unique chat session ID
let sessionId = localStorage.getItem("chatSessionId");

if (!sessionId) {
    sessionId = crypto.randomUUID();
    localStorage.setItem("chatSessionId", sessionId);
}

// Load saved chat history
let chatHistory = JSON.parse(
    localStorage.getItem("chatHistory") || "[]"
);


// Restore chat after refresh
window.addEventListener("DOMContentLoaded", function () {

    const chatBox = document.getElementById("chat-box");

    chatHistory.forEach(chat => {

        const userDiv = document.createElement("div");
        userDiv.className = "user-message";
        userDiv.textContent = chat.user;
        chatBox.appendChild(userDiv);

        const botDiv = document.createElement("div");
        botDiv.className = "bot-message";
        botDiv.textContent = chat.bot;
        chatBox.appendChild(botDiv);

    });

    chatBox.scrollTop = chatBox.scrollHeight;

});


// Send Message
async function sendMessage() {

    const input = document.getElementById("message");
    const chatBox = document.getElementById("chat-box");

    const message = input.value.trim();

    if (message === "") {
        return;
    }

    // Display user message
    const userDiv = document.createElement("div");
    userDiv.className = "user-message";
    userDiv.textContent = message;
    chatBox.appendChild(userDiv);

    input.value = "";

    // Display loading message
    const loadingDiv = document.createElement("div");
    loadingDiv.className = "bot-message";
    loadingDiv.textContent = "Thinking...";
    chatBox.appendChild(loadingDiv);

    chatBox.scrollTop = chatBox.scrollHeight;

    try {

        // Connect with FastAPI
        const response = await fetch(
            "http://127.0.0.1:8000/chat",
            {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    message: message,
                    session_id: sessionId
                })
            }
        );

        if (!response.ok) {
            throw new Error("API request failed");
        }

        const data = await response.json();

        // Display AI response
        loadingDiv.textContent = data.reply;

        // Save conversation in localStorage
        chatHistory.push({
            user: message,
            bot: data.reply
        });

        localStorage.setItem(
            "chatHistory",
            JSON.stringify(chatHistory)
        );

    } catch (error) {

        console.error("Chat Error:", error);
        loadingDiv.textContent = error.message;

    }

    chatBox.scrollTop = chatBox.scrollHeight;

}


// Send message using Enter key
document.getElementById("message").addEventListener(
    "keypress",
    function(event) {

        if (event.key === "Enter") {
            sendMessage();
        }

    }
);


// Reset Chat
async function resetChat() {

    try {

        await fetch("http://127.0.0.1:8000/reset", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                message: "",
                session_id: sessionId
            })
        });

        // Clear saved history
        localStorage.removeItem("chatHistory");
        localStorage.removeItem("chatSessionId");

        // Reload page
        location.reload();

    } catch (error) {

        console.error("Reset Error:", error);
        alert("Unable to reset chat!");

    }

}
