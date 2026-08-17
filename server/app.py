"""
Groot - Brain Server

Runs on:
    Windows laptop

Responsibilities:
    - WebSocket communication with Mac client
    - Face recognition
    - Face enrollment
    - Ollama communication
    - Groot assistant responses
"""

import asyncio
import json
import time
import traceback
from datetime import datetime, timezone

import requests

from fastapi import (
    FastAPI,
    HTTPException,
    WebSocket,
    WebSocketDisconnect,
)

from pydantic import BaseModel

from config import (
    HOST,
    OLLAMA_MODEL,
    OLLAMA_URL,
    PORT,
    SYSTEM_PROMPT,
)

# IMPORTANT:
# This import belongs in app.py.
# Do NOT put this import inside face_recognizer.py.
from face_recognizer import FaceRecognizer


# ============================================================
# APP
# ============================================================

app = FastAPI(
    title="Groot - Brain Server",
    description="Local AI assistant backend",
    version="2.0.0",
)


# ============================================================
# SERVICES
# ============================================================

face_service = FaceRecognizer()


# ============================================================
# REQUEST MODELS
# ============================================================

class FaceEnrollRequest(BaseModel):
    name: str
    image: str


class FaceIdentifyRequest(BaseModel):
    image: str


# ============================================================
# OLLAMA
# ============================================================

def ask_ollama(
    user_text: str,
    user_name: str = "User",
) -> str:
    """
    Send a chat request to Ollama.
    """

    if user_name not in (
        "unknown",
        "no_face",
        "User",
    ):

        identity_context = (
            f"The person speaking to you is "
            f"{user_name}. "
            "Address them naturally when "
            "appropriate."
        )

    else:

        identity_context = (
            "The identity of the person "
            "speaking is unknown. "
            "Do not guess their name."
        )

    messages = [
        {
            "role": "system",
            "content": (
                SYSTEM_PROMPT
                + "\n"
                + identity_context
            ),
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

            # Keep model loaded in RAM
            "keep_alive": "30m",

            # Keep spoken answers short
            "options": {
                "num_predict": 120,
            },
        },
        timeout=120,
    )

    response.raise_for_status()

    data = response.json()

    return data[
        "message"
    ][
        "content"
    ].strip()


# ============================================================
# BASIC ROUTES
# ============================================================

@app.get("/")
def root():

    return {
        "name": "Groot",
        "status": "running",
        "version": "2.0.0",
        "model": OLLAMA_MODEL,
    }


@app.get("/health")
def health():

    return {
        "status": "ok",
        "time": datetime.now(
            timezone.utc
        ).isoformat(),
        "ollama_model": OLLAMA_MODEL,
        "face_system": (
            face_service.status()
        ),
    }


# ============================================================
# FACE API
# ============================================================

@app.get("/face/status")
def face_status():

    return face_service.status()


@app.get("/face/people")
def face_people():

    return {
        "people": (
            face_service.list_people()
        )
    }


@app.post("/face/enroll")
def enroll_face(
    request: FaceEnrollRequest,
):

    try:

        result = face_service.enroll(
            request.name,
            request.image,
        )

        return result

    except ValueError as exc:

        raise HTTPException(
            status_code=400,
            detail=str(exc),
        )


@app.post("/face/identify")
def identify_face(
    request: FaceIdentifyRequest,
):

    return face_service.identify(
        request.image
    )


@app.delete("/face/person/{name}")
def remove_person(
    name: str,
):

    try:

        removed = (
            face_service.remove_person(
                name
            )
        )

        if not removed:

            raise HTTPException(
                status_code=404,
                detail=(
                    f"Person '{name}' "
                    "not found."
                ),
            )

        return {
            "success": True,
            "status": "removed",
            "name": name,
        }

    except ValueError as exc:

        raise HTTPException(
            status_code=400,
            detail=str(exc),
        )


@app.delete("/face/clear")
def clear_faces():

    face_service.clear_database()

    return {
        "success": True,
        "status": "database_cleared",
    }


# ============================================================
# WEBSOCKET
# ============================================================

@app.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket,
):

    await websocket.accept()

    print(
        "[server] client connected"
    )

    # Identity for this connection
    current_user = "unknown"

    try:

        while True:

            raw = (
                await websocket.receive_text()
            )

            # ------------------------------------------------
            # JSON
            # ------------------------------------------------

            try:

                message = json.loads(
                    raw
                )

            except json.JSONDecodeError:

                await websocket.send_text(
                    json.dumps(
                        {
                            "type": "error",
                            "message": (
                                "Invalid JSON."
                            ),
                        }
                    )
                )

                continue

            message_type = (
                message.get("type")
            )

            # =================================================
            # FACE IDENTIFICATION
            # =================================================

            if (
                message_type
                == "face_identify"
            ):

                image = message.get(
                    "image",
                    "",
                )

                if not image:

                    await websocket.send_text(
                        json.dumps(
                            {
                                "type": "error",
                                "message": (
                                    "Face image "
                                    "is required."
                                ),
                            }
                        )
                    )

                    continue

                try:

                    start = time.time()

                    result = (
                        await asyncio.to_thread(
                            face_service.identify,
                            image,
                        )
                    )

                    elapsed = (
                        time.time()
                        - start
                    )

                    print(
                        f"[face] Recognition "
                        f"took {elapsed:.2f}s "
                        f"-> "
                        f"{result.get('name')}"
                    )

                    # Update current identity
                    if (
                        result["status"]
                        == "recognized"
                    ):

                        current_user = (
                            result["name"]
                        )

                    elif (
                        result["status"]
                        in (
                            "unknown",
                            "no_face",
                        )
                    ):

                        current_user = (
                            result["status"]
                        )

                    await websocket.send_text(
                        json.dumps(
                            {
                                "type": (
                                    "face_result"
                                ),
                                **result,
                            }
                        )
                    )

                except Exception:

                    print(
                        "[server] "
                        "FACE ERROR:"
                    )

                    traceback.print_exc()

                    await websocket.send_text(
                        json.dumps(
                            {
                                "type": "error",
                                "message": (
                                    "Face "
                                    "recognition "
                                    "failed."
                                ),
                            }
                        )
                    )

                continue

            # =================================================
            # FACE ENROLLMENT
            # =================================================

            if (
                message_type
                == "face_enroll"
            ):

                name = message.get(
                    "name",
                    "",
                ).strip()

                image = message.get(
                    "image",
                    "",
                )

                if not name or not image:

                    await websocket.send_text(
                        json.dumps(
                            {
                                "type": "error",
                                "message": (
                                    "Name and "
                                    "image are "
                                    "required."
                                ),
                            }
                        )
                    )

                    continue

                try:

                    result = (
                        await asyncio.to_thread(
                            face_service.enroll,
                            name,
                            image,
                        )
                    )

                    await websocket.send_text(
                        json.dumps(
                            {
                                "type": (
                                    "face_enroll_result"
                                ),
                                **result,
                            }
                        )
                    )

                except Exception:

                    print(
                        "[server] "
                        "ENROLLMENT ERROR:"
                    )

                    traceback.print_exc()

                    await websocket.send_text(
                        json.dumps(
                            {
                                "type": "error",
                                "message": (
                                    "Face "
                                    "enrollment "
                                    "failed."
                                ),
                            }
                        )
                    )

                continue

            # =================================================
            # USER TEXT
            # =================================================

            if (
                message_type
                != "user_text"
            ):
                continue

            user_text = message.get(
                "text",
                "",
            ).strip()

            if not user_text:
                continue

            print(
                f"[server] "
                f"{current_user} -> "
                f"{user_text}"
            )

            # =================================================
            # OLLAMA
            # =================================================

            try:

                start = time.time()

                reply = (
                    await asyncio.to_thread(
                        ask_ollama,
                        user_text,
                        current_user,
                    )
                )

                elapsed = (
                    time.time()
                    - start
                )

                print(
                    f"[server] "
                    f"LLM took "
                    f"{elapsed:.2f}s"
                )

                await websocket.send_text(
                    json.dumps(
                        {
                            "type": (
                                "assistant_text"
                            ),
                            "text": reply,
                            "user": (
                                current_user
                            ),
                        }
                    )
                )

            except requests.ConnectionError:

                print(
                    "[server] "
                    "Ollama connection failed."
                )

                await websocket.send_text(
                    json.dumps(
                        {
                            "type": (
                                "assistant_text"
                            ),
                            "text": (
                                "Ollama is not "
                                "running right now. "
                                "Please start "
                                "Ollama and try again."
                            ),
                            "user": (
                                current_user
                            ),
                        }
                    )
                )

            except requests.Timeout:

                print(
                    "[server] "
                    "Ollama request timed out."
                )

                await websocket.send_text(
                    json.dumps(
                        {
                            "type": (
                                "assistant_text"
                            ),
                            "text": (
                                "The AI is taking "
                                "too long to respond. "
                                "Please try again."
                            ),
                            "user": (
                                current_user
                            ),
                        }
                    )
                )

            except Exception:

                print(
                    "[server] "
                    "ERROR handling message:"
                )

                traceback.print_exc()

                try:

                    await websocket.send_text(
                        json.dumps(
                            {
                                "type": (
                                    "assistant_text"
                                ),
                                "text": (
                                    "Sorry, I ran "
                                    "into an error "
                                    "processing that."
                                ),
                                "user": (
                                    current_user
                                ),
                            }
                        )
                    )

                except Exception:
                    pass

    except WebSocketDisconnect:

        print(
            "[server] "
            "client disconnected"
        )

    except Exception:

        print(
            "[server] "
            "WebSocket error:"
        )

        traceback.print_exc()

        try:
            await websocket.close()
        except Exception:
            pass


# ============================================================
# STARTUP
# ============================================================

@app.on_event("startup")
async def startup_event():

    print("=" * 60)

    print(
        "              GROOT BRAIN SERVER"
    )

    print("=" * 60)

    print(
        f"Server      : "
        f"http://{HOST}:{PORT}"
    )

    print(
        f"WebSocket   : "
        f"ws://localhost:{PORT}/ws"
    )

    print(
        f"Ollama      : "
        f"{OLLAMA_URL}"
    )

    print(
        f"Model       : "
        f"{OLLAMA_MODEL}"
    )

    print(
        "Face system : enabled"
    )

    status = (
        face_service.status()
    )

    print(
        f"People      : "
        f"{status['people']}"
    )

    print(
        f"Samples     : "
        f"{status['sample_count']}"
    )

    print("=" * 60)