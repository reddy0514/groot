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
from pathlib import Path
import sys

import requests

# ``python server/app.py`` makes ``server`` the import root. Add the project
# root so the shared protocol package is available in that supported mode.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
SERVER_DIR = Path(__file__).resolve().parent
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from fastapi import (
    FastAPI,
    WebSocket,
    WebSocketDisconnect,
)

from face_recognizer import FaceRecognizer
from shared.messages import ActionResultBroker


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

11. play_youtube

Use this whenever the user asks to play a song, artist, album, or video on
YouTube. Put the exact requested title in `query`; do not invent a YouTube URL.

{
  "type": "play_youtube",
  "query": "Dance Monkey Tones and I official video"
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
- Never use `open_url` with a guessed YouTube video ID. Use `play_youtube`.
"""


# ============================================================
# FACE RECOGNIZER
# ============================================================

face_recognizer = FaceRecognizer()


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
# FACE STATUS / PEOPLE (useful for debugging the DB directly)
# ============================================================

@app.get("/face/status")
def face_status():

    return face_recognizer.status()


@app.get("/face/people")
def face_people():

    return {
        "people": face_recognizer.list_people(),
    }


@app.delete("/face/person/{name}")
def face_remove_person(name: str):

    removed = face_recognizer.remove_person(name)

    return {
        "success": removed,
        "name": name,
    }


# ============================================================
# FACE RECOGNITION
# ============================================================

def identify_face(
    image_b64: str,
) -> dict:
    """
    FaceRecognizer.identify() already returns a fully-formed
    dict, e.g.:

        {
            "success": True,
            "status": "recognized",
            "name": "Praneeth",
            "confidence": 0.71,
            ...
        }

    BUG THIS FIXES:
    The previous version of this function assigned that whole
    dict to a variable called `name` and then compared it
    against string literals like `name == "unknown"`, which is
    never true for a dict -- so those checks always failed and
    fell through to a hardcoded `"status": "recognized"` with
    the ENTIRE dict stuffed into the `"name"` field. On the Mac
    side, ws_client.py then saw that `"name"` wasn't a string
    and coerced it to `"unknown"`, producing the exact
    status=recognized / name=unknown bug regardless of who was
    actually in frame.

    Fix: just relay the status/name that FaceRecognizer.identify()
    already computed correctly, instead of re-deriving it.
    """

    result = face_recognizer.identify(
        image_b64
    )

    return {
        "type": "face_result",
        "status": result.get(
            "status",
            "unknown",
        ),
        "name": result.get(
            "name",
            "unknown",
        ),
        "confidence": result.get(
            "confidence"
        ),
    }


# ============================================================
# PLAN NORMALIZATION
# ============================================================

KNOWN_ACTION_TYPES = {
    "open_app",
    "open_app_and_type",
    "open_textedit_and_type",
    "type_text",
    "press_key",
    "hotkey",
    "open_url",
    "search_web",
    "screenshot",
    "wait",
    "play_youtube",
}


def normalize_plan(
    plan: dict,
) -> dict:
    """
    llama3.2:3b (and small local models generally) reliably
    mixes up the top-level response shape with an individual
    action's own shape when only one action is needed --
    returning e.g. {"type": "open_app_and_type", "app": ...,
    "text": ...} directly instead of wrapping it in
    {"type": "actions", "actions": [...]}. This isn't a
    one-off fluke; the system prompt shows each action's JSON
    shape right next to the top-level shape and they look
    identical, so a small model conflating them is expected
    and will keep happening regardless of prompt wording.

    Detect that collapsed shape and repair it here rather than
    treating it as an unrecognized plan and telling the user
    "I didn't understand that request" for something that was,
    in fact, a perfectly clear and executable single action.
    """

    plan_type = plan.get(
        "type",
        "chat",
    )

    if plan_type in KNOWN_ACTION_TYPES:

        action = {
            key: value
            for key, value in plan.items()
            if key != "response"
        }

        return {
            "type": "actions",
            "response": plan.get(
                "response",
                "Done.",
            ),
            "actions": [
                action
            ],
        }

    return plan


# ============================================================
# HANDLE USER COMMAND
# ============================================================

async def handle_user_text(
    websocket: WebSocket,
    user_text: str,
    action_results: ActionResultBroker,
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

        original_type = plan.get(
            "type"
        )

        plan = normalize_plan(
            plan
        )

        if plan.get("type") != original_type:

            print(
                "[server] Normalized "
                f"collapsed single-action plan "
                f"(was type={original_type!r}) -> ",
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

            results = await action_results.wait(request_id)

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
    action_results = ActionResultBroker()
    command_tasks: set[asyncio.Task] = set()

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

                # ------------------------------------------------
                # IMPORTANT: run this as a background task, NOT
                # awaited inline.
                #
                # handle_user_text() sends an action_request to the
                # Mac and then blocks (via wait_for_action_result)
                # until an "action_result" message arrives back on
                # THIS SAME websocket. But that action_result can
                # only ever be read and dispatched by this very
                # while-loop reaching its receive_text() call again.
                # If we `await handle_user_text(...)` directly here,
                # the loop can never get back around to receive the
                # action_result it's waiting for -- a deadlock every
                # single time an action is requested. The connection
                # would then sit idle until the websocket's own
                # keepalive ping timeout killed it (~20s), which is
                # exactly the "sent 1011 ... keepalive ping timeout"
                # disconnect this used to produce.
                #
                # Running it as a task lets the loop immediately go
                # back to receive_text() and pick up the incoming
                # action_result while handle_user_text() is still
                # waiting on it.
                # ------------------------------------------------

                task = asyncio.create_task(
                    handle_user_text(
                        websocket,
                        user_text,
                        action_results,
                    )
                )
                command_tasks.add(task)
                task.add_done_callback(command_tasks.discard)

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

                    if not isinstance(results, list):
                        results = [{
                            "success": False,
                            "message": "Invalid action results format.",
                        }]

                    action_results.resolve(request_id, results)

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

    finally:
        for task in command_tasks:
            task.cancel()
