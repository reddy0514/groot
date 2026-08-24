"""
Groot - Main Client

Runs on:
    Mac

Security model:

    LOCKED
       ↓
    Camera verifies face
       ↓
    Praneeth recognized
       ↓
    Welcome message
       ↓
    LISTENING
       ↓
    Voice commands
       ↓
    Face disappears
       ↓
    LOCKED again

The microphone is NOT opened while Groot is locked.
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

AUTHORIZED_USER = "Praneeth"

# Face checking while locked.
LOCKED_FACE_INTERVAL = 1.0

# Face checking while authenticated.
AUTHENTICATED_FACE_INTERVAL = 2.0

# Number of consecutive successful recognitions
# required before unlocking.
REQUIRED_FACE_MATCHES = 2

# Number of consecutive failed checks before locking again.
REQUIRED_FACE_FAILURES = 3

# Delay after Groot finishes speaking.
LISTEN_COOLDOWN = 0.8


# ============================================================
# STATES
# ============================================================

LOCKED = "locked"
LISTENING = "listening"


# ============================================================
# GROOT
# ============================================================

class Groot:

    def __init__(self):

        print()
        print("=" * 55)
        print("                    GROOT")
        print("=" * 55)
        print()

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
        # WINDOWS BRAIN
        # ----------------------------------------------------

        print(
            "[groot] Initializing Windows brain..."
        )

        self.brain = BrainClient(
            server_ip=WINDOWS_IP,
            port=SERVER_PORT,
        )

        # ----------------------------------------------------
        # SECURITY STATE
        # ----------------------------------------------------

        self.state = LOCKED

        self.current_user = "unknown"

        self.face_matches = 0
        self.face_failures = 0

        self.running = True

        self.last_face_check = 0.0

    # ========================================================
    # CONNECT
    # ========================================================

    async def connect(self):

        print(
            "[groot] Connecting to Windows brain..."
        )

        await self.brain.connect()

        print(
            "[groot] Brain connected."
        )

    # ========================================================
    # CAMERA
    # ========================================================

    async def start_camera(self):

        started = await asyncio.to_thread(
            self.camera.start
        )

        if not started:

            print(
                "[groot] ERROR: "
                "Could not start camera."
            )

            return False

        return True

    # ========================================================
    # FACE CHECK
    # ========================================================

    async def check_face(self):

        """
        Capture one frame and ask Windows
        who is in front of the camera.
        """

        image = await asyncio.to_thread(
            self.camera.capture_base64,
            75,
        )

        if not image:

            return {
                "status": "camera_error"
            }

        try:

            result = (
                await self.brain.identify_face(
                    image
                )
            )

            return result

        except Exception as exc:

            print(
                "[face] Recognition error:",
                exc,
            )

            return {
                "status": "error"
            }

    # ========================================================
    # LOCKED FACE MONITOR
    # ========================================================

    async def wait_for_authorized_face(self):

        """
        Groot stays here until Praneeth
        is successfully recognized.

        IMPORTANT:
        No microphone is opened here.
        """

        print()
        print(
            "🔒 GROOT LOCKED"
        )

        print(
            "[security] "
            "Waiting for Praneeth..."
        )

        self.face_matches = 0
        self.face_failures = 0

        while self.running:

            result = await self.check_face()

            status = result.get(
                "status"
            )

            name = result.get(
                "name",
                "unknown",
            )

            # ------------------------------------------------
            # Correct person
            # ------------------------------------------------

            if (
                status == "recognized"
                and name.lower()
                == AUTHORIZED_USER.lower()
            ):

                self.face_matches += 1

                print(
                    f"[security] "
                    f"Praneeth detected "
                    f"({self.face_matches}/"
                    f"{REQUIRED_FACE_MATCHES})"
                )

                self.current_user = name

                if (
                    self.face_matches
                    >= REQUIRED_FACE_MATCHES
                ):

                    return True

            # ------------------------------------------------
            # Wrong person
            # ------------------------------------------------

            elif status == "recognized":

                self.face_matches = 0

                print(
                    "[security] "
                    f"Unauthorized person: "
                    f"{name}"
                )

            # ------------------------------------------------
            # Unknown / no face
            # ------------------------------------------------

            elif status in (
                "unknown",
                "no_face",
            ):

                self.face_matches = 0

            # ------------------------------------------------
            # Error
            # ------------------------------------------------

            else:

                self.face_matches = 0

            await asyncio.sleep(
                LOCKED_FACE_INTERVAL
            )

        return False

    # ========================================================
    # UNLOCK
    # ========================================================

    async def unlock(self):

        self.state = LISTENING

        self.current_user = AUTHORIZED_USER

        self.face_failures = 0

        self.face_matches = 0

        print()
        print("=" * 55)
        print(
            f"🔓 AUTHENTICATED: "
            f"{AUTHORIZED_USER}"
        )
        print("=" * 55)

        await self.speak(
            f"Welcome, {AUTHORIZED_USER}."
        )

        await asyncio.sleep(
            LISTEN_COOLDOWN
        )

        print()
        print(
            "🎤 GROOT IS LISTENING"
        )

    # ========================================================
    # AUTHENTICATED FACE CHECK
    # ========================================================

    async def verify_still_present(self):

        """
        Once authenticated, periodically check
        that Praneeth is still in front of the camera.

        If the face disappears repeatedly,
        Groot locks itself again.
        """

        result = await self.check_face()

        status = result.get(
            "status"
        )

        name = result.get(
            "name",
            "unknown",
        )

        if (
            status == "recognized"
            and name.lower()
            == AUTHORIZED_USER.lower()
        ):

            self.face_failures = 0

            return True

        self.face_failures += 1

        print(
            "[security] "
            f"Face verification failed "
            f"({self.face_failures}/"
            f"{REQUIRED_FACE_FAILURES})"
        )

        if (
            self.face_failures
            >= REQUIRED_FACE_FAILURES
        ):

            await self.lock()

            return False

        return True

    # ========================================================
    # LOCK
    # ========================================================

    async def lock(self):

        if self.state == LOCKED:
            return

        print()
        print(
            "🔒 GROOT LOCKED"
        )

        print(
            "[security] "
            "Authorized face no longer detected."
        )

        self.state = LOCKED

        self.current_user = "unknown"

        self.face_matches = 0

        self.face_failures = 0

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

        """
        Microphone is opened only when
        Groot is authenticated.
        """

        if self.state != LISTENING:

            return None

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
        # SECURITY CHECK
        # ----------------------------------------------------

        if self.state != LISTENING:

            print(
                "[security] "
                "Command rejected: Groot locked."
            )

            return

        # ----------------------------------------------------
        # SELF SPEECH
        # ----------------------------------------------------

        if (
            self.audio.is_probably_self_speech(
                text
            )
        ):

            print(
                "[audio] "
                "Ignoring probable self-speech."
            )

            return

        print()
        print(
            f"[user:{self.current_user}] "
            f"{text}"
        )

        # ----------------------------------------------------
        # SEND TO WINDOWS
        # ----------------------------------------------------

        reply = await self.brain.send_text(
            text,
            speaker=self.current_user,
        )

        if not reply:

            return

        print(
            f"[groot] {reply}"
        )

        # ----------------------------------------------------
        # TTS
        # ----------------------------------------------------

        await self.speak(
            reply
        )

        await asyncio.sleep(
            LISTEN_COOLDOWN
        )

    # ========================================================
    # LISTENING LOOP
    # ========================================================

    async def listening_loop(self):

        """
        Main authenticated loop.

        The microphone is only used here.
        """

        last_verified = 0.0

        while (
            self.running
            and self.state == LISTENING
        ):

            now = time.monotonic()

            # ----------------------------------------------
            # Periodic face verification
            # ----------------------------------------------

            if (
                now - last_verified
                >= AUTHENTICATED_FACE_INTERVAL
            ):

                last_verified = now

                still_present = (
                    await self.verify_still_present()
                )

                if not still_present:

                    return

            # ----------------------------------------------
            # Listen
            # ----------------------------------------------

            text = await self.listen()

            if not text:

                continue

            # ----------------------------------------------
            # Exit command
            # ----------------------------------------------

            command = (
                text.lower().strip()
            )

            if command in (
                "quit",
                "exit",
                "goodbye groot",
                "shutdown groot",
            ):

                await self.speak(
                    "Goodbye."
                )

                self.running = False

                return

            # ----------------------------------------------
            # Process
            # ----------------------------------------------

            await self.process_command(
                text
            )

    # ========================================================
    # MAIN SECURITY LOOP
    # ========================================================

    async def run(self):

        # ----------------------------------------------------
        # Connect
        # ----------------------------------------------------

        await self.connect()

        # ----------------------------------------------------
        # Camera
        # ----------------------------------------------------

        camera_started = (
            await self.start_camera()
        )

        if not camera_started:

            print(
                "[groot] Cannot operate without "
                "the camera."
            )

            return

        print()
        print(
            "[security] Camera verification "
            "is required."
        )

        # ====================================================
        # SECURITY LOOP
        # ====================================================

        try:

            while self.running:

                # --------------------------------------------
                # LOCKED
                # --------------------------------------------

                if self.state == LOCKED:

                    authorized = (
                        await self.wait_for_authorized_face()
                    )

                    if not authorized:

                        continue

                    # ----------------------------------------
                    # Welcome
                    # ----------------------------------------

                    await self.unlock()

                # --------------------------------------------
                # LISTENING
                # --------------------------------------------

                if self.state == LISTENING:

                    await self.listening_loop()

        except KeyboardInterrupt:

            print(
                "\n[groot] Interrupted."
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