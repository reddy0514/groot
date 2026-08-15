"""
Groot - Server ("The Brain")
Runs on: Windows laptop
"""

import asyncio
import json
import time
from datetime import datetime

import requests
from fastapi import FastAPI, WebSocket, WebSocketDisconnect

app = FastAPI(title="Groot - Brain Server")

OLLAMA_URL = "http://localhost:11434/api/chat"
OLLAMA_MODEL = "llama3.1"
SYSTEM_PROMPT = (
    "You are Groot, a helpful, concise personal AI assistant running locally. "
    "Keep spoken replies short (2-4 sentences) since they will be read aloud via text-to-speech, "
    "unless the user explicitly asks for detail."
)


def ask_ollama(user_text: str) -> str:
    """Send a chat request to a locally running Ollama model."""
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_text},
    ]

    resp = requests.post(
        OLLAMA_URL,
        json={"model": OLLAMA_MODEL, "messages": messages, "stream": False},
        timeout=120,
    )
    resp.raise_for_status()
    data = resp.json()
    return data["message"]["content"].strip()


@app.get("/health")
def health():
    return {"status": "ok", "time": datetime.utcnow().isoformat()}


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    print("[server] client connected")

    try:
        while True:
            raw = await websocket.receive_text()
            msg = json.loads(raw)

            if msg.get("type") != "user_text":
                continue

            user_text = msg.get("text", "").strip()
            if not user_text:
                continue

            print(f"[server] received -> {user_text}")

            try:
                t0 = time.time()
                reply = await asyncio.to_thread(ask_ollama, user_text)
                print(f"[server] LLM took {time.time() - t0:.2f}s")
                await websocket.send_text(json.dumps({"type": "assistant_text", "text": reply}))
            except Exception:
                import traceback
                print("[server] ERROR handling message:")
                traceback.print_exc()
                try:
                    await websocket.send_text(json.dumps({
                        "type": "assistant_text",
                        "text": "Sorry, I ran into an error processing that. Can you try again?"
                    }))
                except Exception:
                    pass

    except WebSocketDisconnect:
        print("[server] client disconnected")