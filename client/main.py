"""
Groot - Main Client

Runs on:
    Mac laptop

Security:
    1. Start camera
    2. Verify Praneeth's face
    3. Unlock Groot
    4. Say "Welcome, Praneeth."
    5. Start microphone
    6. Continue listening without repeatedly checking the face

Architecture:

    Mac Camera
        ↓
    Face image
        ↓
    Windows Face Recognition
        ↓
    Praneeth verified
        ↓
    Microphone
        ↓
    Speech-to-Text
        ↓
    WebSocket
        ↓
    Windows Ollama
        ↓
    Response
        ↓
    macOS TTS
"""

from __future__ import annotations

import asyncio

from audio import AudioSystem
from camera import Camera
from ws_client import BrainClient


# ============================================================
# CONFIGURATION
# ============================================================

# Windows laptop IP address
WINDOWS_IP = "192.168.1.13"

# Groot WebSocket server port
SERVER_PORT = 8765

# Authorized user
AUTHORIZED_USER = "Praneeth"

# How many successful face recognitions are required
# before Groot unlocks.
#
# 2 is useful because one bad camera frame should not
# immediately unlock the system.
REQUIRED_FACE_MATCHES = 2

# Wait between face attempts while locked.
FACE_CHECK_INTERVAL = 1.0

# Wait after Groot finishes speaking.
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
        print("=" * 60)
        print("                     GROOT")
        print("=" * 60)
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

        self.running = True

    # ========================================================
    # CONNECT TO WINDOWS
    # ========================================================

    async def connect(self):

        print(
            "[groot] Connecting to Windows brain..."
        )

        try:

            await self.brain.connect()

            print(
                "[groot] Connected to Windows brain."
            )

            return True

        except Exception as exc:

            print(
                "[groot] ERROR connecting to Windows:"
            )

            print(exc)

            return False

    # ========================================================
    # START CAMERA
    # ========================================================

    async def start_camera(self):

        print(
            "[groot] Starting camera..."
        )

        started = await asyncio.to_thread(
            self.camera.start
        )

        if not started:

            print(
                "[groot] ERROR: "
                "Camera could not be started."
            )

            return False

        print(
            "[groot] Camera ready."
        )

        return True

    # ========================================================
    # CHECK FACE
    # ========================================================

    async def check_face(self):

        """
        Capture one camera frame and send it
        to Windows for face recognition.
        """

        image_b64 = await asyncio.to_thread(
            self.camera.capture_base64,
            75,
        )

        if not image_b64:

            print(
                "[security] "
                "Could not capture camera frame."
            )

            return {
                "status": "camera_error"
            }

        try:

            result = (
                await self.brain.identify_face(
                    image_b64
                )
            )

            return result

        except Exception as exc:

            print(
                "[security] "
                f"Face recognition error: {exc}"
            )

            return {
                "status": "error"
            }

    # ========================================================
    # VERIFY USER
    # ========================================================

    async def verify_user(self):

        """
        Groot remains LOCKED here.

        The microphone is NOT used.

        It keeps checking the camera until the
        authorized person is recognized.
        """

        print()
        print("=" * 60)
        print("                 🔒 GROOT LOCKED")
        print("=" * 60)

        print()
        print(
            f"[security] Looking for "
            f"{AUTHORIZED_USER}..."
        )

        print(
            "[security] "
            "Microphone is OFF."
        )

        self.face_matches = 0

        while self.running:

            result = await self.check_face()

            status = result.get(
                "status",
                "unknown",
            )

            name = result.get(
                "name",
                "unknown",
            )

            # ------------------------------------------------
            # PRANEETH FOUND
            # ------------------------------------------------

            if (
                status == "recognized"
                and name.lower()
                == AUTHORIZED_USER.lower()
            ):

                self.face_matches += 1

                confidence = result.get(
                    "confidence",
                    None,
                )

                if confidence is not None:

                    print(
                        "[security] "
                        f"{name} detected "
                        f"(confidence="
                        f"{confidence}) "
                        f"[{self.face_matches}/"
                        f"{REQUIRED_FACE_MATCHES}]"
                    )

                else:

                    print(
                        "[security] "
                        f"{name} detected "
                        f"[{self.face_matches}/"
                        f"{REQUIRED_FACE_MATCHES}]"
                    )

                # --------------------------------------------
                # Enough matching frames
                # --------------------------------------------

                if (
                    self.face_matches
                    >= REQUIRED_FACE_MATCHES
                ):

                    self.current_user = name

                    return True

            # ------------------------------------------------
            # SOMEONE ELSE
            # ------------------------------------------------

            elif status == "recognized":

                self.face_matches = 0

                print(
                    "[security] "
                    f"Unauthorized face detected: "
                    f"{name}"
                )

                print(
                    "[security] "
                    "Groot remains locked."
                )

            # ------------------------------------------------
            # UNKNOWN
            # ------------------------------------------------

            elif status == "unknown":

                self.face_matches = 0

                print(
                    "[security] "
                    "Face not recognized."
                )

            # ------------------------------------------------
            # NO FACE
            # ------------------------------------------------

            elif status == "no_face":

                self.face_matches = 0

                print(
                    "[security] "
                    "No face detected."
                )

            # ------------------------------------------------
            # NO DATABASE
            # ------------------------------------------------

            elif status == "no_known_faces":

                self.face_matches = 0

                print(
                    "[security] "
                    "No enrolled faces found "
                    "on Windows server."
                )

                print(
                    "[security] "
                    "Enroll Praneeth first."
                )

            # ------------------------------------------------
            # CAMERA ERROR
            # ------------------------------------------------

            elif status == "camera_error":

                self.face_matches = 0

                print(
                    "[security] "
                    "Camera error."
                )

            # ------------------------------------------------
            # SERVER ERROR
            # ------------------------------------------------

            else:

                self.face_matches = 0

                print(
                    "[security] "
                    "Face result:",
                    result,
                )

            await asyncio.sleep(
                FACE_CHECK_INTERVAL
            )

        return False

    # ========================================================
    # UNLOCK
    # ========================================================

    async def unlock(self):

        """
        Unlock Groot after successful face verification.

        IMPORTANT:
        From this point onward we DO NOT perform
        another face check during this session.
        """

        self.state = LISTENING

        self.current_user = AUTHORIZED_USER

        print()
        print("=" * 60)
        print(
            f"             🔓 VERIFIED"
        )
        print(
            f"             {AUTHORIZED_USER}"
        )
        print("=" * 60)

        # ----------------------------------------------------
        # Welcome message
        # ----------------------------------------------------

        await self.speak(
            f"Welcome, {AUTHORIZED_USER}."
        )

        await asyncio.sleep(
            LISTEN_COOLDOWN
        )

        print()
        print(
            "🎤 GROOT IS NOW LISTENING"
        )

        print(
            f"[security] "
            f"Authenticated user: "
            f"{self.current_user}"
        )

        print()

    # ========================================================
    # SPEAK
    # ========================================================

    async def speak(
        self,
        text: str,
    ):

        if not text:
            return

        text = str(text).strip()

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
        Listen for speech.

        This function is ONLY called after
        successful face authentication.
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

        text = text.strip()

        if not text:
            return

        # ----------------------------------------------------
        # SECURITY CHECK
        # ----------------------------------------------------

        if self.state != LISTENING:

            print(
                "[security] "
                "Command rejected. "
                "Groot is locked."
            )

            return

        # ----------------------------------------------------
        # ANTI SELF-HEARING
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

        # ----------------------------------------------------
        # PRINT USER COMMAND
        # ----------------------------------------------------

        print()
        print(
            f"[{self.current_user}] "
            f"{text}"
        )

        # ----------------------------------------------------
        # SEND TO WINDOWS
        # ----------------------------------------------------

        try:

            reply = await self.brain.send_text(
                text,
                speaker=self.current_user,
            )

        except Exception as exc:

            print(
                "[brain] "
                f"Communication error: {exc}"
            )

            return

        if not reply:

            print(
                "[brain] "
                "No response received."
            )

            return

        # ----------------------------------------------------
        # RESPONSE
        # ----------------------------------------------------

        print()
        print(
            f"[Groot] {reply}"
        )

        # ----------------------------------------------------
        # SPEAK
        # ----------------------------------------------------

        await self.speak(
            reply
        )

        # ----------------------------------------------------
        # COOLDOWN
        # ----------------------------------------------------

        await asyncio.sleep(
            LISTEN_COOLDOWN
        )

    # ========================================================
    # LISTENING LOOP
    # ========================================================

    async def listening_loop(self):

        """
        Main voice loop.

        NO FACE CHECKING HAPPENS HERE.

        Face authentication already happened once
        before this function was called.
        """

        print()
        print(
            "--------------------------------------------"
        )
        print(
            "              LISTENING MODE"
        )
        print(
            "--------------------------------------------"
        )

        while (
            self.running
            and self.state == LISTENING
        ):

            # ----------------------------------------------
            # Listen
            # ----------------------------------------------

            text = await self.listen()

            # Nobody spoke
            if not text:
                continue

            # ----------------------------------------------
            # Normalize command
            # ----------------------------------------------

            command = (
                text.lower().strip()
            )

            # ----------------------------------------------
            # Exit
            # ----------------------------------------------

            if command in (
                "quit",
                "exit",
                "goodbye groot",
                "shutdown groot",
            ):

                print(
                    "[groot] Shutdown command received."
                )

                await self.speak(
                    "Goodbye."
                )

                self.running = False

                break

            # ----------------------------------------------
            # Process command
            # ----------------------------------------------

            await self.process_command(
                text
            )

    # ========================================================
    # MAIN
    # ========================================================

    async def run(self):

        # ----------------------------------------------------
        # STEP 1
        # ----------------------------------------------------

        connected = await self.connect()

        if not connected:

            print(
                "[groot] "
                "Cannot connect to Windows brain."
            )

            return

        # ----------------------------------------------------
        # STEP 2
        # ----------------------------------------------------

        camera_started = (
            await self.start_camera()
        )

        if not camera_started:

            print(
                "[groot] "
                "Camera is required for "
                "authentication."
            )

            await self.shutdown()

            return

        # ----------------------------------------------------
        # STEP 3
        # ----------------------------------------------------
        # FACE VERIFICATION
        # ----------------------------------------------------

        print()
        print(
            "[security] "
            "Starting face verification..."
        )

        verified = (
            await self.verify_user()
        )

        if not verified:

            print(
                "[security] "
                "User could not be verified."
            )

            await self.shutdown()

            return

        # ----------------------------------------------------
        # STEP 4
        # ----------------------------------------------------
        # UNLOCK
        # ----------------------------------------------------

        await self.unlock()

        # ----------------------------------------------------
        # STEP 5
        # ----------------------------------------------------
        # MICROPHONE
        # ----------------------------------------------------

        await self.listening_loop()

        # ----------------------------------------------------
        # STEP 6
        # ----------------------------------------------------

        await self.shutdown()

    # ========================================================
    # SHUTDOWN
    # ========================================================

    async def shutdown(self):

        print()
        print(
            "[groot] Shutting down..."
        )

        self.running = False

        # ----------------------------------------------------
        # Camera
        # ----------------------------------------------------

        try:

            await asyncio.to_thread(
                self.camera.stop
            )

        except Exception:
            pass

        # ----------------------------------------------------
        # WebSocket
        # ----------------------------------------------------

        try:

            await self.brain.close()

        except Exception:
            pass

        self.state = LOCKED

        self.current_user = "unknown"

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