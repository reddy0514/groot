"""
Groot - WebSocket Client

Runs on:
    Mac laptop

Connects to:
    Groot Brain Server running on Windows

Features:
    - Text communication
    - Face identification
    - Face enrollment
    - Automatic connection
    - Reconnection
    - Server error handling
"""

import asyncio
import base64
import json
from pathlib import Path
from typing import Optional

import websockets


class BrainClient:

    def __init__(
        self,
        server_ip: str = "192.168.1.13",
        port: int = 8765,
    ):
        self.server_ip = server_ip
        self.port = port

        self.uri = (
            f"ws://{server_ip}:{port}/ws"
        )

        self.ws = None

        self.connected = False

    # =========================================================
    # CONNECTION
    # =========================================================

    async def connect(self):
        """
        Connect to Groot Windows server.
        """

        if self.ws is not None:
            try:
                if not self.ws.closed:
                    return
            except Exception:
                pass

        print(
            f"[ws_client] Connecting to "
            f"{self.uri}"
        )

        try:

            self.ws = await websockets.connect(
                self.uri,
                ping_interval=20,
                ping_timeout=20,
                close_timeout=5,
                max_size=10 * 1024 * 1024,
            )

            self.connected = True

            print(
                "[ws_client] Connected to Groot!"
            )

        except Exception as exc:

            self.connected = False

            print(
                f"[ws_client] Connection failed: "
                f"{exc}"
            )

            raise

    async def ensure_connected(self):
        """
        Make sure WebSocket is connected.
        """

        if not self.connected:
            await self.connect()

    # =========================================================
    # SEND / RECEIVE
    # =========================================================

    async def _send_and_receive(
        self,
        payload: dict,
        timeout: float = 120,
    ) -> dict:
        """
        Send JSON message and wait for response.
        """

        await self.ensure_connected()

        try:

            await self.ws.send(
                json.dumps(payload)
            )

            raw = await asyncio.wait_for(
                self.ws.recv(),
                timeout=timeout,
            )

            return json.loads(raw)

        except (
            websockets.ConnectionClosed,
            websockets.ConnectionClosedError,
            websockets.ConnectionClosedOK,
        ):

            print(
                "[ws_client] Connection lost."
            )

            self.connected = False

            self.ws = None

            raise

        except asyncio.TimeoutError:

            print(
                "[ws_client] Server response "
                "timed out."
            )

            raise

        except json.JSONDecodeError:

            print(
                "[ws_client] Invalid JSON "
                "received from server."
            )

            return {
                "type": "error",
                "message": (
                    "Invalid response from server."
                ),
            }

    # =========================================================
    # TEXT
    # =========================================================

    async def send_text(
        self,
        text: str,
        speaker: str = "reddy",
    ) -> str:
        """
        Send text to Groot and return
        the assistant's response.
        """

        text = text.strip()

        if not text:
            return ""

        payload = {
            "type": "user_text",
            "text": text,
            "speaker": speaker,
        }

        try:

            msg = await self._send_and_receive(
                payload,
                timeout=120,
            )

            if msg.get(
                "type"
            ) == "assistant_text":

                return msg.get(
                    "text",
                    "",
                )

            if msg.get(
                "type"
            ) == "error":

                return (
                    "[server error] "
                    + msg.get(
                        "message",
                        "Unknown server error.",
                    )
                )

            return ""

        except Exception as exc:

            return (
                "[connection error] "
                f"{exc}"
            )

    # =========================================================
    # FACE IMAGE
    # =========================================================

    @staticmethod
    def image_to_base64(
        image_path: str,
    ) -> str:
        """
        Read an image file and convert it
        to Base64.
        """

        path = Path(image_path)

        if not path.exists():
            raise FileNotFoundError(
                f"Image not found: {image_path}"
            )

        image_bytes = path.read_bytes()

        return base64.b64encode(
            image_bytes
        ).decode("utf-8")

    # =========================================================
    # FACE IDENTIFICATION
    # =========================================================

    async def identify_face(
        self,
        image_b64: str,
    ) -> dict:
        """
        Send a face image to Windows server
        for recognition.
        """

        payload = {
            "type": "face_identify",
            "image": image_b64,
        }

        try:

            result = await self._send_and_receive(
                payload,
                timeout=60,
            )

            if result.get(
                "type"
            ) == "face_result":

                return result

            if result.get(
                "type"
            ) == "error":

                return {
                    "success": False,
                    "status": "error",
                    "message": result.get(
                        "message",
                        "Face recognition error.",
                    ),
                }

            return result

        except Exception as exc:

            return {
                "success": False,
                "status": "connection_error",
                "message": str(exc),
            }

    # =========================================================
    # FACE IDENTIFICATION FROM FILE
    # =========================================================

    async def identify_face_from_file(
        self,
        image_path: str,
    ) -> dict:
        """
        Identify a face from an image file.
        """

        image_b64 = (
            self.image_to_base64(
                image_path
            )
        )

        return await self.identify_face(
            image_b64
        )

    # =========================================================
    # FACE ENROLLMENT
    # =========================================================

    async def enroll_face(
        self,
        name: str,
        image_b64: str,
    ) -> dict:
        """
        Enroll a face sample.
        """

        payload = {
            "type": "face_enroll",
            "name": name,
            "image": image_b64,
        }

        try:

            result = await self._send_and_receive(
                payload,
                timeout=60,
            )

            if result.get(
                "type"
            ) == "face_enroll_result":

                return result

            if result.get(
                "type"
            ) == "error":

                return {
                    "success": False,
                    "status": "error",
                    "message": result.get(
                        "message",
                        "Enrollment error.",
                    ),
                }

            return result

        except Exception as exc:

            return {
                "success": False,
                "status": "connection_error",
                "message": str(exc),
            }

    # =========================================================
    # ENROLL FROM FILE
    # =========================================================

    async def enroll_face_from_file(
        self,
        name: str,
        image_path: str,
    ) -> dict:
        """
        Enroll a face from an image file.
        """

        image_b64 = (
            self.image_to_base64(
                image_path
            )
        )

        return await self.enroll_face(
            name,
            image_b64,
        )

    # =========================================================
    # CLOSE
    # =========================================================

    async def close(self):
        """
        Close WebSocket connection.
        """

        if self.ws is not None:

            try:
                await self.ws.close()

            except Exception:
                pass

        self.ws = None
        self.connected = False

        print(
            "[ws_client] Connection closed."
        )


# =============================================================
# MANUAL TEST
# =============================================================

async def manual_test():

    # IMPORTANT:
    # Change this to your Windows laptop IP.
    WINDOWS_IP = "192.168.1.13"

    client = BrainClient(
        server_ip=WINDOWS_IP,
        port=8765,
    )

    try:

        await client.connect()

        print()
        print(
            "===================================="
        )
        print(
            "       GROOT CONNECTION TEST"
        )
        print(
            "===================================="
        )

        print(
            "Connected to:",
            client.uri,
        )

        print()
        print(
            "Type a message."
        )

        print(
            "Type 'quit' to exit."
        )

        print()

        while True:

            text = await asyncio.to_thread(
                input,
                "You: ",
            )

            text = text.strip()

            if text.lower() in (
                "quit",
                "exit",
            ):

                break

            if not text:
                continue

            reply = await client.send_text(
                text,
                speaker="reddy",
            )

            print(
                f"Groot: {reply}"
            )

    except KeyboardInterrupt:

        print(
            "\n[ws_client] Stopped."
        )

    except Exception as exc:

        print(
            f"[ws_client] ERROR: {exc}"
        )

    finally:

        await client.close()


# =============================================================
# ENTRY POINT
# =============================================================

if __name__ == "__main__":

    asyncio.run(
        manual_test()
    )