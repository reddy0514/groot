"""
Groot - Main Client

Runs on:
    Mac laptop

Responsibilities:
    - Camera
    - Face identification
    - Microphone
    - Speech recognition
    - WebSocket communication
    - Text-to-speech
"""

from __future__ import annotations

import asyncio
import time

from audio import AudioSystem
from camera import Camera
from ws_client import BrainClient


# ============================================================
# CONFIGURATION
# ============================================================

WINDOWS_IP = "192.168.1.13"

SERVER_PORT = 8765

DEFAULT_SPEAKER = "reddy"

# How often Groot checks the face.
# 5 seconds is enough for a personal assistant.
FACE_CHECK_INTERVAL = 5.0

# Wait after Groot finishes speaking
# before opening microphone again.
LISTEN_COOLDOWN = 0.8


# ============================================================
# GROOT
# ============================================================

class Groot:

    def __init__(self):

        print()
        print(
            "========================================"
        )
        print(
            "          GROOT AI ASSISTANT"
        )
        print(
            "========================================"
        )

        # ----------------------------------------------------
        # Audio
        # ----------------------------------------------------

        print(
            "[groot] Initializing audio..."
        )

        self.audio = AudioSystem(
            voice="Samantha"
        )

        # ----------------------------------------------------
        # Camera
        # ----------------------------------------------------

        print(
            "[groot] Initializing camera..."
        )

        self.camera = Camera(
            camera_index=0,
            width=640,
            height=480,
        )

        # ----------------------------------------------------
        # WebSocket
        # ----------------------------------------------------

        print(
            "[groot] Initializing brain connection..."
        )

        self.brain = BrainClient(
            server_ip=WINDOWS_IP,
            port=SERVER_PORT,
        )

        # ----------------------------------------------------
        # Identity
        # ----------------------------------------------------

        self.current_user = "unknown"

        self.last_face_check = 0.0

        self.running = True

        print()
        print(
            "[groot] Initialization complete."
        )

    # ========================================================
    # CONNECT
    # ========================================================

    async def connect(self):

        print(
            "[groot] Connecting to Windows brain..."
        )

        await self.brain.connect()

        print(
            "[groot] Connected to Groot brain."
        )

    # ========================================================
    # FACE
    # ========================================================

    async def identify_user(
        self,
        force: bool = False,
    ):
        """
        Capture a camera frame and ask the
        Windows server to identify the person.
        """

        now = time.monotonic()

        if not force:

            if (
                now
                - self.last_face_check
                < FACE_CHECK_INTERVAL
            ):

                return self.current_user

        self.last_face_check = now

        print(
            "[groot] Checking face..."
        )

        image_b64 = (
            await asyncio.to_thread(
                self.camera.capture_base64,
                75,
            )
        )

        if not image_b64:

            print(
                "[groot] Camera frame unavailable."
            )

            return self.current_user

        result = (
            await self.brain.identify_face(
                image_b64
            )
        )

        status = result.get(
            "status"
        )

        if status == "recognized":

            name = result.get(
                "name",
                "unknown",
            )

            confidence = result.get(
                "confidence",
                0.0,
            )

            self.current_user = name

            print(
                f"[groot] "
                f"Recognized: {name} "
                f"(confidence={confidence})"
            )

        elif status == "unknown":

            if self.current_user != "unknown":

                print(
                    "[groot] "
                    "Face is not recognized."
                )

            self.current_user = "unknown"

        elif status == "no_face":

            print(
                "[groot] No face detected."
            )

            self.current_user = "unknown"

        else:

            print(
                "[groot] Face result:",
                result,
            )

        return self.current_user

    # ========================================================
    # SPEAK
    # ========================================================

    async def speak(
        self,
        text: str,
    ):

        if not text:
            return

        # TTS is blocking, so run it outside
        # the asyncio event loop.
        await asyncio.to_thread(
            self.audio.speak,
            text,
        )

    # ========================================================
    # LISTEN
    # ========================================================

    async def listen(self):

        return await asyncio.to_thread(
            self.audio.stt.listen_once
        )

    # ========================================================
    # PROCESS ONE COMMAND
    # ========================================================

    async def process_command(
        self,
        text: str,
    ):

        text = text.strip()

        if not text:
            return

        print()
        print(
            f"[groot] User: {text}"
        )

        # ----------------------------------------------------
        # Ignore Groot's own voice
        # ----------------------------------------------------

        if (
            self.audio.is_probably_self_speech(
                text
            )
        ):

            print(
                "[groot] Ignoring "
                "probable self-speech."
            )

            return

        # ----------------------------------------------------
        # Send to Windows brain
        # ----------------------------------------------------

        reply = await self.brain.send_text(
            text,
            speaker=self.current_user,
        )

        if not reply:
            return

        print(
            f"[groot] Groot: {reply}"
        )

        # ----------------------------------------------------
        # Speak
        # ----------------------------------------------------

        await self.speak(
            reply
        )

        # ----------------------------------------------------
        # Cooldown
        # ----------------------------------------------------

        await asyncio.sleep(
            LISTEN_COOLDOWN
        )

    # ========================================================
    # MAIN LOOP
    # ========================================================

    async def run(self):

        await self.connect()

        # ----------------------------------------------------
        # Start camera
        # ----------------------------------------------------

        camera_started = (
            await asyncio.to_thread(
                self.camera.start
            )
        )

        if not camera_started:

            print(
                "[groot] WARNING: "
                "Camera could not start."
            )

            print(
                "[groot] Continuing without "
                "face recognition."
            )

        else:

            # Initial face check
            await self.identify_user(
                force=True
            )

        # ----------------------------------------------------
        # Welcome
        # ----------------------------------------------------

        if self.current_user != "unknown":

            greeting = (
                f"Hello {self.current_user}. "
                "I'm Groot. How can I help?"
            )

        else:

            greeting = (
                "Hello. I'm Groot. "
                "How can I help?"
            )

        await self.speak(
            greeting
        )

        await asyncio.sleep(
            LISTEN_COOLDOWN
        )

        print()
        print(
            "========================================"
        )
        print(
            "              GROOT READY"
        )
        print(
            "========================================"
        )

        print(
            "Say something..."
        )

        # ====================================================
        # LOOP
        # ====================================================

        try:

            while self.running:

                # --------------------------------------------
                # Face recognition
                # --------------------------------------------

                if camera_started:

                    await self.identify_user()

                # --------------------------------------------
                # Listen
                # --------------------------------------------

                text = await self.listen()

                if not text:
                    continue

                # --------------------------------------------
                # Exit commands
                # --------------------------------------------

                normalized = (
                    text.lower().strip()
                )

                if normalized in (
                    "quit",
                    "exit",
                    "goodbye groot",
                    "shutdown groot",
                ):

                    print(
                        "[groot] Shutting down..."
                    )

                    await self.speak(
                        "Goodbye."
                    )

                    break

                # --------------------------------------------
                # Process
                # --------------------------------------------

                await self.process_command(
                    text
                )

        except KeyboardInterrupt:

            print(
                "[groot] Interrupted."
            )

        finally:

            await self.shutdown()

    # ========================================================
    # SHUTDOWN
    # ========================================================

    async def shutdown(self):

        print(
            "[groot] Shutting down..."
        )

        self.running = False

        # Camera
        await asyncio.to_thread(
            self.camera.stop
        )

        # WebSocket
        await self.brain.close()

        print(
            "[groot] Goodbye."
        )


# =============================================================
# ENTRY POINT
# =============================================================

async def main():

    groot = Groot()

    await groot.run()


if __name__ == "__main__":

    asyncio.run(
        main()
    )