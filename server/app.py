"""
Groot - Brain Server

Runs on:
    Windows laptop

Responsibilities:
    - FastAPI
    - WebSocket
    - Face recognition
    - Ollama
    - Action planning

IMPORTANT:

Windows does NOT perform Mac actions.

Windows only decides what the Mac should do.

The Mac receives action_request messages
and executes them locally.
"""

from __future__ import annotations

import asyncio
import json
import time
import traceback
import uuid
from datetime import datetime, timezone

import requests

from fastapi import (
    FastAPI,
    WebSocket,
    WebSocketDisconnect,
)

from face_recognizer import FaceRecognizer


# ============================================================
# FASTAPI
# ============================================================

app = FastAPI(
    title="Groot - Brain Server",
    version="2.0.0",
)


# ============================================================
# CONFIGURATION
# ============================================================

OLLAMA_URL = (
    "http://localhost:11434/api/chat"
)

OLLAMA_MODEL = "llama3.2:3b"


# ============================================================
# GENERAL GROOT PROMPT
# ============================================================

SYSTEM_PROMPT = """
You are Groot, a helpful local personal AI assistant.

The user is speaking to you through a MacBook.

Keep normal spoken responses short, usually 2-4 sentences.

You can also control the user's MacBook.

When the user asks you to perform a computer action,
return a JSON action plan.

When the user is simply asking a question,
return a normal JSON chat response.

You MUST return valid JSON only.

Use exactly one of these formats.

NORMAL CHAT:

{
  "type": "chat",
  "response": "your short spoken response"
}

ACTION:

{
  "type": "actions",
  "response": "short spoken response after the action",
  "actions": [
    {
      "type": "open_app",
      "app": "TextEdit"
    }
  ]
}

AVAILABLE ACTIONS:

1. open_app

{
  "type": "open_app",
  "app": "TextEdit"
}

2. open_app_and_type

{
  "type": "open_app_and_type",
  "app": "TextEdit",
  "text": "Hello Groot"
}

3. open_textedit_and_type

{
  "type": "open_textedit_and_type",
  "text": "Hello Groot"
}

4. type_text

{
  "type": "type_text",
  "text": "Hello Groot"
}

5. press_key

{
  "type": "press_key",
  "key": "enter"
}

6. hotkey

{
  "type": "hotkey",
  "keys": ["command", "s"]
}

7. open_url

{
  "type": "open_url",
  "url": "https://example.com"
}

8. search_web

{
  "type": "search_web",
  "query": "Python FastAPI tutorial"
}

9. screenshot

{
  "type": "screenshot",
  "path": "~/Desktop/groot_screenshot.png"
}

10. wait

{
  "type": "wait",
  "seconds": 2
}

IMPORTANT RULES:

- Never invent an action type.
- Never use shell commands.
- Never use terminal commands.
- Never use arbitrary Python.
- Never execute destructive actions.
- Use only the available actions.
- If the user asks for something that cannot be performed,
  return a chat response explaining that.
- For writing text, preserve the user's requested text exactly.
- If the user says "notepad" on macOS, use TextEdit.
- If the user asks to open VS Code, use "Visual Studio Code".
"""


# ============================================================
# FACE RECOGNIZER
# ============================================================

face_recognizer = FaceRecognizer()


# ============================================================
# PENDING ACTION REQUESTS
# ============================================================

pending_action_results = {}


# ============================================================
# OLLAMA
# ============================================================

def ask_ollama(
    user_text: str,
) -> dict:

    messages = [
        {
            "role": "system",
            "content": SYSTEM_PROMPT,
        },
        {
            "role": "user",
            "content": user_text,
        },
    ]

    response = requests.post(
        OLLAMA_URL,
        json={
            "model": OLLAMA_MODEL,
            "messages": messages,
            "stream": False,
            "keep_alive": "30m",

            # Ask Ollama for JSON.
            "format": "json",

            "options": {
                "num_predict": 300,
                "temperature": 0.1,
            },
        },
        timeout=120,
    )

    response.raise_for_status()

    data = response.json()

    content = (
        data["message"]["content"]
        .strip()
    )

    print(
        "[ollama] Raw:",
        content,
    )

    try:

        parsed = json.loads(
            content
        )

    except json.JSONDecodeError:

        print(
            "[ollama] Invalid JSON."
        )

        return {
            "type": "chat",
            "response": content,
        }

    if not isinstance(
        parsed,
        dict,
    ):

        return {
            "type": "chat",
            "response": str(parsed),
        }

    return parsed


# ============================================================
# HEALTH
# ============================================================

@app.get("/health")
def health():

    return {
        "status": "ok",
        "service": "groot-brain",
        "time": datetime.now(
            timezone.utc
        ).isoformat(),
        "ollama_model": OLLAMA_MODEL,
    }


# ============================================================
# FACE RECOGNITION
# ============================================================

def identify_face(
    image_b64: str,
) -> dict:

    name = face_recognizer.identify(
        image_b64
    )

    if name == "no_face":

        return {
            "type": "face_result",
            "status": "no_face",
            "name": "unknown",
        }

    if name == "unknown":

        return {
            "type": "face_result",
            "status": "unknown",
            "name": "unknown",
        }

    return {
        "type": "face_result",
        "status": "recognized",
        "name": name,
    }


# ============================================================
# WAIT FOR ACTION RESULT
# ============================================================

async def wait_for_action_result(
    websocket: WebSocket,
    request_id: str,
    timeout: float = 60.0,
):

    start = time.monotonic()

    while (
        time.monotonic() - start
        < timeout
    ):

        if request_id in pending_action_results:

            return pending_action_results.pop(
                request_id
            )

        await asyncio.sleep(
            0.05
        )

    return None


# ============================================================
# HANDLE USER COMMAND
# ============================================================

async def handle_user_text(
    websocket: WebSocket,
    user_text: str,
):

    print()
    print(
        f"[server] received -> "
        f"{user_text}"
    )

    try:

        t0 = time.time()

        plan = await asyncio.to_thread(
            ask_ollama,
            user_text,
        )

        elapsed = (
            time.time() - t0
        )

        print(
            f"[server] Ollama took "
            f"{elapsed:.2f}s"
        )

        print(
            "[server] Plan:",
            plan,
        )

        plan_type = plan.get(
            "type",
            "chat",
        )

        # ====================================================
        # NORMAL CHAT
        # ====================================================

        if plan_type == "chat":

            reply = plan.get(
                "response",
                "I'm here.",
            )

            await websocket.send_text(
                json.dumps({
                    "type": "assistant_text",
                    "text": str(reply),
                })
            )

            return

        # ====================================================
        # ACTIONS
        # ====================================================

        if plan_type == "actions":

            actions = plan.get(
                "actions",
                [],
            )

            if not isinstance(
                actions,
                list,
            ):

                await websocket.send_text(
                    json.dumps({
                        "type": "assistant_text",
                        "text": (
                            "I couldn't understand "
                            "that action."
                        ),
                    })
                )

                return

            # ------------------------------------------------
            # Generate request ID
            # ------------------------------------------------

            request_id = str(
                uuid.uuid4()
            )

            print(
                "[server] Sending action request:",
                request_id,
            )

            # ------------------------------------------------
            # Send actions to Mac
            # ------------------------------------------------

            await websocket.send_text(
                json.dumps({
                    "type": "action_request",
                    "request_id": request_id,
                    "actions": actions,
                })
            )

            # ------------------------------------------------
            # Wait for Mac
            # ------------------------------------------------

            results = (
                await wait_for_action_result(
                    websocket,
                    request_id,
                )
            )

            if results is None:

                await websocket.send_text(
                    json.dumps({
                        "type": "assistant_text",
                        "text": (
                            "The Mac action "
                            "timed out."
                        ),
                    })
                )

                return

            print(
                "[server] Action results:",
                results,
            )

            # ------------------------------------------------
            # Tell Groot what happened
            # ------------------------------------------------

            successful = all(
                item.get(
                    "success",
                    False,
                )
                for item in results
                if isinstance(
                    item,
                    dict,
                )
            )

            response_text = plan.get(
                "response",
                "Done.",
            )

            if not successful:

                response_text = (
                    "I couldn't complete "
                    "that action."
                )

            await websocket.send_text(
                json.dumps({
                    "type": "assistant_text",
                    "text": str(
                        response_text
                    ),
                })
            )

            return

        # ====================================================
        # UNKNOWN PLAN
        # ====================================================

        await websocket.send_text(
            json.dumps({
                "type": "assistant_text",
                "text": (
                    "I didn't understand "
                    "that request."
                ),
            })
        )

    except Exception:

        print(
            "[server] ERROR handling message:"
        )

        traceback.print_exc()

        try:

            await websocket.send_text(
                json.dumps({
                    "type": "assistant_text",
                    "text": (
                        "Sorry, I ran into "
                        "an error processing that."
                    ),
                })
            )

        except Exception:
            pass


# ============================================================
# WEBSOCKET
# ============================================================

@app.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket,
):

    await websocket.accept()

    print(
        "[server] Mac client connected."
    )

    try:

        while True:

            raw = (
                await websocket.receive_text()
            )

            msg = json.loads(
                raw
            )

            message_type = msg.get(
                "type"
            )

            # =================================================
            # FACE
            # =================================================

            if message_type == "face_identify":

                image_b64 = msg.get(
                    "image",
                    "",
                )

                if not image_b64:

                    await websocket.send_text(
                        json.dumps({
                            "type": "face_result",
                            "status": "error",
                            "name": "unknown",
                        })
                    )

                    continue

                result = await asyncio.to_thread(
                    identify_face,
                    image_b64,
                )

                await websocket.send_text(
                    json.dumps(result)
                )

                continue

            # =================================================
            # USER TEXT
            # =================================================

            if message_type == "user_text":

                user_text = msg.get(
                    "text",
                    "",
                ).strip()

                if not user_text:

                    continue

                await handle_user_text(
                    websocket,
                    user_text,
                )

                continue

            # =================================================
            # ACTION RESULT
            # =================================================

            if message_type == "action_result":

                request_id = msg.get(
                    "request_id"
                )

                results = msg.get(
                    "results",
                    [],
                )

                if request_id:

                    pending_action_results[
                        request_id
                    ] = results

                    print(
                        "[server] Received action result:",
                        request_id,
                    )

                continue

            # =================================================
            # UNKNOWN MESSAGE
            # =================================================

            print(
                "[server] Ignoring unknown "
                f"message type: {message_type}"
            )

    except WebSocketDisconnect:

        print(
            "[server] Mac client disconnected."
        )

    except Exception:

        print(
            "[server] WebSocket error:"
        )

        traceback.print_exc()