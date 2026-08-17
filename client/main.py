"""
Groot - Main Client

Runs on:
    Mac laptop

Features:
    - Continuous camera
    - Automatic face enrollment
    - Periodic face recognition
    - Microphone
    - Speech-to-text
    - Windows WebSocket brain
    - Ollama
    - macOS text-to-speech
"""

from __future__ import annotations

import asyncio
import time

from audio import AudioSystem
from camera import Camera
from ws_client import BrainClient


# ============================================================
# CONFIG
# ============================================================

WINDOWS_IP = "192.168.1.13"
SERVER_PORT = 8765

USER_NAME = "Praneeth"

# Runtime recognition interval
FACE_CHECK_INTERVAL = 2.0

# Enrollment
ENROLLMENT_SAMPLES = 8
ENROLLMENT_INTERVAL = 0.8

# TTS cooldown
LISTEN_COOLDOWN = 0.8


# ============================================================
# GROOT
# ============================================================

class Groot:

    def __init__(self):

        print()
        print("=" * 50)
        print("             GROOT")
        print("=" * 50)

        # ----------------------------------------------------
        # AUDIO
        # ----------------------------------------------------

        print("[groot] Initializing audio...")

        self.audio = AudioSystem(
            voice="Samantha"
        )

        # ----------------------------------------------------
        # CAMERA
        # ----------------------------------------------------

        print("[groot] Initializing camera...")

        self.camera = Camera(
            camera_index=0,
            width=640,
            height=480,
        )

        # ----------------------------------------------------
        # BRAIN
        # ----------------------------------------------------

        print(
            "[groot] Initializing Windows brain..."
        )

        self.brain = BrainClient(
            server_ip=WINDOWS_IP,
            port=SERVER_PORT,
        )

        # ----------------------------------------------------
        # STATE
        # ----------------------------------------------------

        self.current_user = "unknown"

        self.last_face_check = 0.0

        self.running = True

    # ========================================================
    # CONNECT
    # ========================================================

    async def connect(self):

        await self.brain.connect()

        print(
            "[groot] Connected to Windows brain."
        )

    # ========================================================
    # CHECK WHETHER FACE DATABASE EXISTS
    # ========================================================

    async def has_enrolled_faces(self):

        try:

            # Use WebSocket identification only if needed.
            # The server's REST endpoint is not used here.
            #
            # Instead, capture a frame and ask the server.
            image = await asyncio.to_thread(
                self.camera.capture_base64,
                70,
            )

            if not image:
                return False

            result = (
                await self.brain.identify_face(
                    image
                )
            )

            status = result.get(
                "status"
            )

            return status != "no_known_faces"

        except Exception as exc:

            print(
                "[groot] Could not check "
                f"face database: {exc}"
            )

            return False

    # ========================================================
    # AUTOMATIC ENROLLMENT
    # ========================================================

    async def enroll_user(self):

        print()
        print("=" * 50)
        print("       FACE ENROLLMENT")
        print("=" * 50)

        print()
        print(
            f"Look at the camera, {USER_NAME}."
        )

        print(
            f"I will automatically collect "
            f"{ENROLLMENT_SAMPLES} good samples."
        )

        print(
            "Move your head naturally during enrollment."
        )

        print(
            "Please do not move too quickly."
        )

        print()

        successful = 0

        attempts = 0

        max_attempts = 40

        last_attempt = 0.0

        while (
            successful
            < ENROLLMENT_SAMPLES
            and attempts < max_attempts
        ):

            now = time.monotonic()

            if (
                now - last_attempt
                < ENROLLMENT_INTERVAL
            ):

                await asyncio.sleep(
                    0.05
                )

                continue

            last_attempt = now

            attempts += 1

            image = await asyncio.to_thread(
                self.camera.capture_base64,
                80,
            )

            if not image:

                print(
                    "[enroll] Camera frame failed."
                )

                continue

            result = (
                await self.brain.enroll_face(
                    USER_NAME,
                    image,
                )
            )

            status = result.get(
                "status"
            )

            if status == "enrolled":

                successful += 1

                print(
                    f"[enroll] "
                    f"Sample "
                    f"{successful}/"
                    f"{ENROLLMENT_SAMPLES} saved."
                )

            elif status == "duplicate_face":

                print(
                    "[enroll] Similar sample "
                    "already exists. "
                    "Changing position..."
                )

            elif status == "no_face":

                print(
                    "[enroll] No face detected."
                )

            elif status == "multiple_faces":

                print(
                    "[enroll] Multiple faces "
                    "detected. "
                    "Only you should be visible."
                )

            elif status == "poor_quality":

                print(
                    "[enroll] Poor image quality: "
                    f"{result.get('reason')}"
                )

            elif status == "face_too_small":

                print(
                    "[enroll] Move closer "
                    "to the camera."
                )

            elif status == "sample_limit_reached":

                print(
                    "[enroll] Server sample limit "
                    "reached."
                )

                break

            else:

                print(
                    "[enroll] Result:",
                    result,
                )

        print()

        if successful >= ENROLLMENT_SAMPLES:

            print(
                "=" * 50
            )

            print(
                f"[enroll] SUCCESS!"
            )

            print(
                f"[enroll] "
                f"{USER_NAME} is now registered."
            )

            print(
                "=" * 50
            )

            return True

        print(
            "[enroll] Enrollment did not "
            "collect enough samples."
        )

        return False

    # ========================================================
    # FACE RECOGNITION
    # ========================================================

    async def identify_user(
        self,
        force: bool = False,
    ):

        now = time.monotonic()

        if not force:

            if (
                now
                - self.last_face_check
                < FACE_CHECK_INTERVAL
            ):
                return self.current_user

        self.last_face_check = now

        image = await asyncio.to_thread(
            self.camera.capture_base64,
            75,
        )

        if not image:
            return self.current_user

        result = (
            await self.brain.identify_face(
                image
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
                0,
            )

            if name != self.current_user:

                print(
                    f"[groot] "
                    f"User recognized: "
                    f"{name}"
                )

            self.current_user = name

            print(
                f"[face] {name} "
                f"confidence={confidence}"
            )

        elif status == "unknown":

            self.current_user = "unknown"

        elif status == "no_face":

            self.current_user = "unknown"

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
    # PROCESS COMMAND
    # ========================================================

    async def process_command(
        self,
        text: str,
    ):

        if not text:
            return

        # ----------------------------------------------------
        # Self speech protection
        # ----------------------------------------------------

        if (
            self.audio.is_probably_self_speech(
                text
            )
        ):

            print(
                "[groot] Ignoring probable "
                "self-speech."
            )

            return

        print(
            f"[groot] "
            f"{self.current_user}: "
            f"{text}"
        )

        # ----------------------------------------------------
        # Send to Windows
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

        await asyncio.sleep(
            LISTEN_COOLDOWN
        )

    # ========================================================
    # MAIN
    # ========================================================

    async def run(self):

        await self.connect()

        # ----------------------------------------------------
        # CAMERA
        # ----------------------------------------------------

        camera_started = (
            await asyncio.to_thread(
                self.camera.start
            )
        )

        if not camera_started:

            print(
                "[groot] Camera unavailable."
            )

            return

        # ----------------------------------------------------
        # CHECK FACE DATABASE
        # ----------------------------------------------------

        has_faces = (
            await self.has_enrolled_faces()
        )

        # ----------------------------------------------------
        # FIRST TIME
        # ----------------------------------------------------

        if not has_faces:

            print()
            print(
                "[groot] No enrolled faces found."
            )

            enrolled = (
                await self.enroll_user()
            )

            if not enrolled:

                print(
                    "[groot] Starting without "
                    "face recognition."
                )

        # ----------------------------------------------------
        # RECOGNIZE
        # ----------------------------------------------------

        await self.identify_user(
            force=True
        )

        # ----------------------------------------------------
        # GREETING
        # ----------------------------------------------------

        if (
            self.current_user
            != "unknown"
        ):

            greeting = (
                f"Hello "
                f"{self.current_user}. "
                "I'm Groot. "
                "How can I help?"
            )

        else:

            greeting = (
                "Hello. "
                "I'm Groot. "
                "How can I help?"
            )

        await self.speak(
            greeting
        )

        await asyncio.sleep(
            LISTEN_COOLDOWN
        )

        print()
        print("=" * 50)
        print("            GROOT READY")
        print("=" * 50)
        print()

        # ====================================================
        # CONTINUOUS LOOP
        # ====================================================

        try:

            while self.running:

                # --------------------------------------------
                # Periodic face recognition
                # --------------------------------------------

                await self.identify_user()

                # --------------------------------------------
                # Listen
                # --------------------------------------------

                text = await self.listen()

                if not text:
                    continue

                # --------------------------------------------
                # Exit
                # --------------------------------------------

                if text.lower().strip() in (
                    "quit",
                    "exit",
                    "goodbye groot",
                    "shutdown groot",
                ):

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

        finally:

            await self.shutdown()

    # ========================================================
    # SHUTDOWN
    # ========================================================

    async def shutdown(self):

        self.running = False

        print(
            "[groot] Shutting down..."
        )

        await asyncio.to_thread(
            self.camera.stop
        )

        await self.brain.close()

        print(
            "[groot] Shutdown complete."
        )


# ============================================================
# ENTRY POINT
# ============================================================

async def main():

    groot = Groot()

    await groot.run()


if __name__ == "__main__":

    asyncio.run(
        main()
    )