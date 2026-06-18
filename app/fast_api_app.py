# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
import os

import google.auth
import google.auth.exceptions
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from google.adk.cli.fast_api import get_fast_api_app
from google.cloud import logging as google_cloud_logging

from app.app_utils.telemetry import setup_telemetry
from app.app_utils.typing import Feedback

setup_telemetry()
has_gcp_credentials = True
try:
    _, project_id = google.auth.default()
    logging_client = google_cloud_logging.Client()
    logger = logging_client.logger(__name__)
except Exception:
    has_gcp_credentials = False
    project_id = os.environ.get("GOOGLE_CLOUD_PROJECT", "mock-project-id")
    class FallbackLogger:
        def __init__(self, name: str):
            import logging
            self._logger = logging.getLogger(name)
        def log_struct(self, info: dict, severity: str = "INFO"):
            self._logger.info(f"[{severity}] Struct: {info}")
        def info(self, msg, *args, **kwargs):
            self._logger.info(msg, *args, **kwargs)
        def error(self, msg, *args, **kwargs):
            self._logger.error(msg, *args, **kwargs)
        def warning(self, msg, *args, **kwargs):
            self._logger.warning(msg, *args, **kwargs)
    logger = FallbackLogger(__name__)

allow_origins = (
    os.getenv("ALLOW_ORIGINS", "").split(",") if os.getenv("ALLOW_ORIGINS") else None
)

# Artifact bucket for ADK (created by Terraform, passed via env var)
logs_bucket_name = os.environ.get("LOGS_BUCKET_NAME")

AGENT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# In-memory session configuration - no persistent storage
session_service_uri = None

artifact_service_uri = f"gs://{logs_bucket_name}" if logs_bucket_name else None

app: FastAPI = get_fast_api_app(
    agents_dir=AGENT_DIR,
    web=True,
    artifact_service_uri=artifact_service_uri,
    allow_origins=allow_origins,
    session_service_uri=session_service_uri,
    otel_to_cloud=has_gcp_credentials,
)
app.title = "customer-support-agent"
app.description = "API for interacting with the Agent customer-support-agent"


@app.post("/feedback")
def collect_feedback(feedback: Feedback) -> dict[str, str]:
    """Collect and log feedback.

    Args:
        feedback: The feedback data to log

    Returns:
        Success message
    """
    logger.log_struct(feedback.model_dump(), severity="INFO")
    return {"status": "success"}


# Custom HTML Route
@app.get("/chat", response_class=HTMLResponse)
def get_chat_ui():
    html_content = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Shipping Support Console</title>
    <!-- Google Fonts -->
    <link href="https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;600;800&family=Press+Start+2P&family=Space+Mono:wght@400;700&display=swap" rel="stylesheet">
    <style>
        :root {
            --bg-color: #11111b;
            --surface-color: #1e1e2e;
            --surface-accent: #313244;
            --text-color: #cdd6f4;
            --text-muted: #a6adc8;
            --primary: #89b4fa;      /* Blue */
            --secondary: #a6e3a1;    /* Green */
            --warning: #f9e2af;      /* Yellow */
            --error: #f38ba8;        /* Red */
            --glow-color: rgba(137, 180, 250, 0.4);
            --font-main: 'Outfit', sans-serif;
            --font-mono: 'Space Mono', monospace;
            --font-retro: 'Press Start 2P', monospace;
        }

        * {
            box-sizing: border-box;
            margin: 0;
            padding: 0;
        }

        body {
            background-color: var(--bg-color);
            color: var(--text-color);
            font-family: var(--font-main);
            height: 100vh;
            display: flex;
            justify-content: center;
            align-items: center;
            overflow: hidden;
        }

        /* Scanline Overlay on the whole page for retro vibe */
        .scanlines {
            position: fixed;
            top: 0; left: 0; width: 100%; height: 100%;
            background: linear-gradient(
                rgba(18, 16, 16, 0) 50%, 
                rgba(0, 0, 0, 0.15) 50%
            );
            background-size: 100% 4px;
            z-index: 9999;
            pointer-events: none;
        }

        .console-container {
            width: 95vw;
            max-width: 1200px;
            height: 90vh;
            background: rgba(30, 30, 46, 0.7);
            border: 2px solid var(--surface-accent);
            border-radius: 16px;
            box-shadow: 0 8px 32px 0 rgba(0, 0, 0, 0.5), 0 0 15px var(--glow-color);
            backdrop-filter: blur(8px);
            -webkit-backdrop-filter: blur(8px);
            display: flex;
            overflow: hidden;
        }

        /* Left side: Chat area */
        .chat-section {
            flex: 1;
            display: flex;
            flex-direction: column;
            border-right: 2px solid var(--surface-accent);
            height: 100%;
        }

        .chat-header {
            padding: 20px;
            border-bottom: 2px solid var(--surface-accent);
            display: flex;
            justify-content: space-between;
            align-items: center;
            background: rgba(17, 17, 27, 0.5);
        }

        .chat-title h1 {
            font-size: 1.5rem;
            font-weight: 800;
            letter-spacing: 0.5px;
            background: linear-gradient(45deg, var(--primary), var(--secondary));
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
        }

        .chat-title p {
            font-size: 0.85rem;
            color: var(--text-muted);
            margin-top: 2px;
        }

        .system-badge {
            font-family: var(--font-retro);
            font-size: 8px;
            color: var(--secondary);
            background: rgba(166, 227, 161, 0.1);
            padding: 6px 10px;
            border: 1px solid var(--secondary);
            border-radius: 4px;
            animation: pulse 2s infinite alternate;
        }

        .chat-messages {
            flex: 1;
            padding: 24px;
            overflow-y: auto;
            display: flex;
            flex-direction: column;
            gap: 20px;
            scroll-behavior: smooth;
        }

        /* Chat bubbles */
        .message {
            display: flex;
            gap: 12px;
            max-width: 80%;
            align-items: flex-start;
        }

        .message.user {
            align-self: flex-end;
            flex-direction: row-reverse;
        }

        .message.agent {
            align-self: flex-start;
        }

        .avatar {
            width: 36px;
            height: 36px;
            border-radius: 50%;
            display: flex;
            justify-content: center;
            align-items: center;
            font-size: 1rem;
            flex-shrink: 0;
            border: 1px solid var(--surface-accent);
        }

        .message.user .avatar {
            background: var(--primary);
            color: var(--bg-color);
        }

        .message.agent .avatar {
            background: var(--surface-accent);
            color: var(--secondary);
        }

        .bubble {
            padding: 12px 18px;
            border-radius: 12px;
            line-height: 1.5;
            font-size: 0.95rem;
            word-wrap: break-word;
        }

        .message.user .bubble {
            background: var(--primary);
            color: var(--bg-color);
            border-top-right-radius: 2px;
            font-weight: 500;
        }

        .message.agent .bubble {
            background: var(--surface-color);
            color: var(--text-color);
            border-top-left-radius: 2px;
            border: 1px solid var(--surface-accent);
        }

        .chat-input-area {
            padding: 20px;
            border-top: 2px solid var(--surface-accent);
            background: rgba(17, 17, 27, 0.3);
        }

        .input-wrapper {
            display: flex;
            gap: 12px;
            background: var(--surface-color);
            border: 1px solid var(--surface-accent);
            border-radius: 8px;
            padding: 6px 12px;
            align-items: center;
            transition: border-color 0.3s;
        }

        .input-wrapper:focus-within {
            border-color: var(--primary);
            box-shadow: 0 0 8px rgba(137, 180, 250, 0.2);
        }

        .chat-input {
            flex: 1;
            background: transparent;
            border: none;
            outline: none;
            color: var(--text-color);
            font-family: var(--font-main);
            font-size: 1rem;
            padding: 8px 0;
            resize: none;
            height: 40px;
            max-height: 120px;
        }

        .send-btn {
            background: var(--primary);
            color: var(--bg-color);
            border: none;
            outline: none;
            padding: 10px 20px;
            border-radius: 6px;
            font-family: var(--font-main);
            font-weight: 600;
            cursor: pointer;
            transition: opacity 0.2s, transform 0.1s;
            display: flex;
            align-items: center;
            justify-content: center;
        }

        .send-btn:hover {
            opacity: 0.9;
        }

        .send-btn:active {
            transform: scale(0.97);
        }

        /* Right side: Character Dashboard */
        .character-section {
            width: 360px;
            background: rgba(17, 17, 27, 0.6);
            display: flex;
            flex-direction: column;
            padding: 24px;
            gap: 24px;
            height: 100%;
        }

        .monitor-frame {
            border: 10px solid #2b2b36;
            border-radius: 8px;
            background: #0d0d16;
            padding: 12px;
            box-shadow: inset 0 0 20px rgba(0,0,0,0.8), 0 0 10px rgba(137, 180, 250, 0.15);
            position: relative;
        }

        .monitor-screen {
            aspect-ratio: 1.2;
            width: 100%;
            background: #131322;
            border: 2px solid #1a1a2e;
            border-radius: 4px;
            display: flex;
            justify-content: center;
            align-items: center;
            overflow: hidden;
            position: relative;
        }

        .monitor-screen::after {
            content: " ";
            display: block;
            position: absolute;
            top: 0; left: 0; bottom: 0; right: 0;
            background: radial-gradient(circle, rgba(137, 180, 250, 0.08) 0%, rgba(0, 0, 0, 0.4) 100%);
            pointer-events: none;
        }

        /* Pixel art talking animations */
        .pixel-face {
            width: 80%;
            height: 80%;
            image-rendering: pixelated;
        }

        @keyframes blink {
            0%, 90%, 100% { transform: scaleY(1); }
            95% { transform: scaleY(0.1); }
        }

        .eye-left {
            transform-origin: 20px 24px;
            animation: blink 4s infinite;
        }

        .eye-right {
            transform-origin: 44px 24px;
            animation: blink 4s infinite;
        }

        @keyframes talk {
            0%, 100% { transform: scaleY(1); }
            25% { transform: scaleY(2.5) translateY(-2px); }
            50% { transform: scaleY(0.5) translateY(0.5px); }
            75% { transform: scaleY(2) translateY(-1px); }
        }

        /* Talking animation triggers when .talking class is added to .pixel-face */
        .talking #mouth {
            transform-origin: 32px 46px;
            animation: talk 0.3s infinite;
        }

        .diagnostic-panel {
            flex: 1;
            border: 1px solid var(--surface-accent);
            border-radius: 8px;
            background: rgba(30, 30, 46, 0.4);
            padding: 16px;
            display: flex;
            flex-direction: column;
            gap: 12px;
            font-family: var(--font-mono);
            font-size: 0.8rem;
        }

        .diagnostic-title {
            font-family: var(--font-retro);
            font-size: 8px;
            color: var(--primary);
            border-bottom: 1px solid var(--surface-accent);
            padding-bottom: 8px;
            margin-bottom: 4px;
        }

        .diag-row {
            display: flex;
            justify-content: space-between;
            align-items: center;
        }

        .diag-label {
            color: var(--text-muted);
        }

        .diag-value {
            font-weight: bold;
        }

        .status-active {
            color: var(--secondary);
            animation: blinker 1.5s linear infinite;
        }

        .status-route {
            color: var(--warning);
        }

        @keyframes blinker {
            50% { opacity: 0; }
        }

        @keyframes pulse {
            0% { box-shadow: 0 0 0 0 rgba(166, 227, 161, 0.4); }
            70% { box-shadow: 0 0 0 6px rgba(166, 227, 161, 0); }
            100% { box-shadow: 0 0 0 0 rgba(166, 227, 161, 0); }
        }

        /* Scrollbar styles */
        ::-webkit-scrollbar {
            width: 8px;
        }
        ::-webkit-scrollbar-track {
            background: transparent;
        }
        ::-webkit-scrollbar-thumb {
            background: var(--surface-accent);
            border-radius: 4px;
        }
        ::-webkit-scrollbar-thumb:hover {
            background: var(--text-muted);
        }

        /* Typing indicator */
        .typing-indicator {
            display: flex;
            gap: 4px;
            align-items: center;
            height: 20px;
        }

        .typing-dot {
            width: 6px;
            height: 6px;
            background: var(--text-muted);
            border-radius: 50%;
            animation: typingBounce 1.4s infinite both;
        }

        .typing-dot:nth-child(2) { animation-delay: .2s; }
        .typing-dot:nth-child(3) { animation-delay: .4s; }

        @keyframes typingBounce {
            0%, 80%, 100% { transform: scale(0); }
            40% { transform: scale(1); }
        }

        @media (max-width: 800px) {
            .console-container {
                flex-direction: column;
                height: 95vh;
            }
            .character-section {
                width: 100%;
                height: auto;
                flex-direction: row;
                padding: 16px;
                border-top: 2px solid var(--surface-accent);
            }
            .monitor-frame {
                width: 120px;
                padding: 4px;
                border-width: 4px;
            }
            .diagnostic-panel {
                flex: 1;
            }
        }
    </style>
</head>
<body>
    <div class="scanlines"></div>
    <div class="console-container">
        <!-- Chat Area -->
        <div class="chat-section">
            <div class="chat-header">
                <div class="chat-title">
                    <h1>Shipping Assistant</h1>
                    <p>Support agent console v2.0</p>
                </div>
                <div class="system-badge">AI ACTIVE</div>
            </div>

            <div class="chat-messages" id="chatMessages">
                <!-- Welcome Message -->
                <div class="message agent">
                    <div class="avatar">🤖</div>
                    <div class="bubble">
                        Hello! I am your shipping company representative. How can I help you today? I can answer questions about shipping rates, package tracking, delivery, or returns.
                    </div>
                </div>
            </div>

            <div class="chat-input-area">
                <div class="input-wrapper">
                    <textarea class="chat-input" id="chatInput" placeholder="Ask about rates, tracking, delivery or returns..."></textarea>
                    <button class="send-btn" id="sendBtn">SEND</button>
                </div>
            </div>
        </div>

        <!-- Character & Diagnostics Area -->
        <div class="character-section">
            <div class="monitor-frame">
                <div class="monitor-screen">
                    <!-- Retro 8-bit animated SVG face -->
                    <svg class="pixel-face" id="pixelFace" viewBox="0 0 64 64">
                        <!-- Screen inner border shadow -->
                        <rect x="0" y="0" width="64" height="64" fill="none" />
                        
                        <!-- Eyes (8-bit blocks) -->
                        <rect class="eye-left glow" x="14" y="20" width="8" height="8" fill="#89b4fa" />
                        <rect class="eye-right glow" x="42" y="20" width="8" height="8" fill="#89b4fa" />
                        
                        <!-- Cheeks -->
                        <rect x="10" y="32" width="4" height="2" fill="#f38ba8" opacity="0.6" />
                        <rect x="50" y="32" width="4" height="2" fill="#f38ba8" opacity="0.6" />
                        
                        <!-- Mouth (8-bit block that scales during talk animation) -->
                        <rect id="mouth" class="glow" x="22" y="44" width="20" height="4" fill="#a6e3a1" />
                    </svg>
                </div>
            </div>

            <div class="diagnostic-panel">
                <div class="diagnostic-title">DIAGNOSTIC CONSOLE</div>
                <div class="diag-row">
                    <span class="diag-label">SYSTEM STATE:</span>
                    <span class="diag-value status-active">ONLINE</span>
                </div>
                <div class="diag-row">
                    <span class="diag-label">SESSION ID:</span>
                    <span class="diag-value" id="diagSession" style="font-size: 10px; color: var(--text-muted);">---</span>
                </div>
                <div class="diag-row">
                    <span class="diag-label">ROUTE:</span>
                    <span class="diag-value status-route" id="diagRoute">IDLE</span>
                </div>
                <div class="diag-row">
                    <span class="diag-label">SYS RESP:</span>
                    <span class="diag-value" id="diagResp">OK</span>
                </div>
                <div class="diag-row" style="margin-top: auto; border-top: 1px dashed var(--surface-accent); padding-top: 8px;">
                    <span class="diag-label" style="font-size: 7px;">VER: google-adk-2.2.0</span>
                    <span class="diag-value" style="font-size: 7px; color: var(--text-muted);">LOC: LOCAL_DEV</span>
                </div>
            </div>
        </div>
    </div>

    <script>
        const chatMessages = document.getElementById('chatMessages');
        const chatInput = document.getElementById('chatInput');
        const sendBtn = document.getElementById('sendBtn');
        const diagSession = document.getElementById('diagSession');
        const diagRoute = document.getElementById('diagRoute');
        const diagResp = document.getElementById('diagResp');
        const pixelFace = document.getElementById('pixelFace');

        // Generate a unique session ID
        const sessionId = 'session_' + Math.random().toString(36).substring(2, 11);
        diagSession.textContent = sessionId;

        // Initialize session on page load
        async function initSession() {
            try {
                const res = await fetch(`/apps/app/users/default_user/sessions/${sessionId}`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: '{}'
                });
                if (res.ok) {
                    console.log('Session initialized:', sessionId);
                } else {
                    console.error('Session initialization failed:', res.statusText);
                }
            } catch (err) {
                console.error('Error initializing session:', err);
            }
        }
        initSession();

        // Auto-grow input field
        chatInput.addEventListener('input', function() {
            this.style.height = 'auto';
            this.style.height = (this.scrollHeight - 10) + 'px';
        });

        // Send message handler
        async function sendMessage() {
            const text = chatInput.value.trim();
            if (!text) return;

            // Clear input and reset height
            chatInput.value = '';
            chatInput.style.height = '40px';

            // Append user message bubble
            appendMessage(text, 'user');

            // Scroll to bottom
            scrollToBottom();

            // Append typing bubble
            const typingBubble = appendTypingIndicator();
            scrollToBottom();

            // Trigger talking/thinking face
            pixelFace.classList.add('talking');
            diagRoute.textContent = 'ROUTING...';
            diagRoute.style.color = 'var(--warning)';

            try {
                const response = await fetch('/run_sse', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        app_name: 'app',
                        user_id: 'default_user',
                        session_id: sessionId,
                        new_message: {
                            role: 'user',
                            parts: [{ text: text }]
                        },
                        streaming: true
                    })
                });

                if (!response.ok) {
                    throw new Error('Server returned ' + response.status);
                }

                // Remove typing bubble
                typingBubble.remove();

                // Create agent response bubble
                const agentBubble = appendMessage('', 'agent');
                const bubbleContent = agentBubble.querySelector('.bubble');

                const reader = response.body.getReader();
                const decoder = new TextDecoder();
                let buffer = '';

                while (true) {
                    const { value, done } = await reader.read();
                    if (done) break;

                    buffer += decoder.decode(value, { stream: true });
                    const lines = buffer.split('\\n');
                    buffer = lines.pop(); // save trailing partial line

                    for (const line of lines) {
                        const trimmed = line.trim();
                        if (!trimmed.startsWith('data:')) continue;

                        try {
                            const eventData = JSON.parse(trimmed.slice(5));
                            
                            // 1. Text streaming
                            if (eventData.content && eventData.content.parts) {
                                for (const part of eventData.content.parts) {
                                    if (part.text) {
                                        bubbleContent.textContent += part.text;
                                        scrollToBottom();
                                    }
                                }
                            }
                            
                            // 2. Routing events (from classify_query node)
                            if (eventData.route) {
                                diagRoute.textContent = eventData.route.toUpperCase();
                                if (eventData.route === 'shipping') {
                                    diagRoute.style.color = 'var(--secondary)';
                                } else {
                                    diagRoute.style.color = 'var(--error)';
                                }
                            }
                        } catch (err) {
                            console.error('Error parsing SSE line:', err);
                        }
                    }
                }
            } catch (err) {
                console.error(err);
                typingBubble.remove();
                appendMessage('Error: ' + err.message + '. Make sure the agent is running and you have configured a valid GEMINI_API_KEY.', 'agent');
                diagRoute.textContent = 'ERROR';
                diagRoute.style.color = 'var(--error)';
            } finally {
                // Return face to idle
                pixelFace.classList.remove('talking');
                scrollToBottom();
            }
        }

        // Helper to append message bubbles
        function appendMessage(text, sender) {
            const messageDiv = document.createElement('div');
            messageDiv.className = 'message ' + sender;

            const avatarDiv = document.createElement('div');
            avatarDiv.className = 'avatar';
            avatarDiv.textContent = sender === 'user' ? '👤' : '🤖';

            const bubbleDiv = document.createElement('div');
            bubbleDiv.className = 'bubble';
            bubbleDiv.textContent = text;

            messageDiv.appendChild(avatarDiv);
            messageDiv.appendChild(bubbleDiv);
            chatMessages.appendChild(messageDiv);
            return messageDiv;
        }

        // Helper to append typing indicator
        function appendTypingIndicator() {
            const messageDiv = document.createElement('div');
            messageDiv.className = 'message agent';

            const avatarDiv = document.createElement('div');
            avatarDiv.className = 'avatar';
            avatarDiv.textContent = '🤖';

            const bubbleDiv = document.createElement('div');
            bubbleDiv.className = 'bubble';
            
            const typingDiv = document.createElement('div');
            typingDiv.className = 'typing-indicator';
            typingDiv.innerHTML = `
                <div class="typing-dot"></div>
                <div class="typing-dot"></div>
                <div class="typing-dot"></div>
            `;
            
            bubbleDiv.appendChild(typingDiv);
            messageDiv.appendChild(avatarDiv);
            messageDiv.appendChild(bubbleDiv);
            chatMessages.appendChild(messageDiv);
            return messageDiv;
        }

        function scrollToBottom() {
            chatMessages.scrollTop = chatMessages.scrollHeight;
        }

        // Event listeners
        sendBtn.addEventListener('click', sendMessage);
        chatInput.addEventListener('keydown', function(e) {
            if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                sendMessage();
            }
        });
    </script>
</body>
</html>
"""
    return HTMLResponse(content=html_content)


# Main execution
if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
