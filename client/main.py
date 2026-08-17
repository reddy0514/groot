"""
Groot - Main entry point

Runs on:
    Mac laptop

Responsibilities:
    1. Listen for the user
    2. Convert speech to text
    3. Send text to Windows brain server
    4. Receive response
    5. Speak response
    6. Return to listening

Anti-self-hearing design:i

    LISTENING
        ↓
    THINKING
        ↓
    SPEAKING
        ↓
    COOLDOWN
        ↓
    LISTENING

GROOT never intentionally listens while its TTS is running.

Run:

    python3 main.py --server 192.168.1.13
"""

from __future__ import annotations

import argparse
import asyncio
import time
from enum import Enum

from audio import SpeechToText, TextToSpeech
from ws_client import BrainClient


# ---------------------------------------------------------
# Configuration
# ---------------------------------------------------------

EXIT_PHRASES = {
    "quit",
    "stop",
    "exit",
    "goodbye groot",
    "quit groot",
    "stop listening",
    "shut down",
    "shutdown",
}

DEFAULT_SPEAKER = "reddy"

# Time after GROOT finishes speaking before microphone opens.
# Increase to 1.5 or 2.0 if your speakers are loud.
POST_SPEECH_COOLDOWN = 1.0

# Ignore speech that looks like GROOT's own recently spoken text.
SELF_SPEECH_PROTECTION_SECONDS = 4.0

# Minimum time between processing commands.
COMMAND_COOLDOWN = 0.25


# ---------------------------------------------------------
# Assistant states
# ---------------------------------------------------------

class GrootState(Enum):
    STARTING = "starting"
    LISTENING = "listening"
    THINKING = "thinking"
    SPEAKING = "speaking"
    COOLDOWN = "cooldown"
    SHUTTING_DOWN = "shutting_down"


# ---------------------------------------------------------
# Utility functions
# ---------------------------------------------------------

def normalize_command(text: str) -> str:
    """
    Normalize a recognized command for comparisons.
    """

    return (
        text
        .lower()
        .strip()
        .strip(" .,!?")
    )


def is_exit_command(text: str) -> bool:
    """
    Determine whether the user wants GROOT to stop.
    """

    normalized = normalize_command(text)

    if normalized in EXIT_PHRASES:
        return True

    return False


# ---------------------------------------------------------
# GROOT
# ---------------------------------------------------------

class Groot:
    def __init__(
        self,
        server_ip: str,
        speaker: str = DEFAULT_SPEAKER,
    ):
        self.server_ip = server_ip
        self.speaker = speaker

        self.state = GrootState.STARTING

        self.stt = SpeechToText()

        self.tts = TextToSpeech(
            voice="Samantha",
            rate=185,
        )

        self.brain = BrainClient(
            server_ip,
        )

        self.last_spoken_text = ""
        self.last_spoken_at = 0.0

        self.last_command_at = 0.0

    # -----------------------------------------------------
    # State
    # -----------------------------------------------------

    def set_state(self, state: GrootState):
        self.state = state

        print(
            f"[main] State: {state.value.upper()}"
        )

    # -----------------------------------------------------
    # Speaking
    # -----------------------------------------------------

    async def speak(self, text: str):
        """
        Speak without blocking the asyncio event loop.

        IMPORTANT:
        TextToSpeech.say() itself blocks until macOS finishes
        speaking.
        """

        if not text:
            return

        self.set_state(
            GrootState.SPEAKING
        )

        self.last_spoken_text = text
        self.last_spoken_at = time.monotonic()

        await asyncio.to_thread(
            self.tts.say,
            text,
        )

        # Give the room/microphone time to settle.
        self.set_state(
            GrootState.COOLDOWN
        )

        print(
            "[audio] Waiting for speaker echo to settle..."
        )

        await asyncio.sleep(
            POST_SPEECH_COOLDOWN
        )

    # -----------------------------------------------------
    # Self speech detection
    # -----------------------------------------------------

    def is_recent_self_speech(
        self,
        heard: str,
    ) -> bool:
        """
        Determine whether the microphone probably heard GROOT.
        """

        if not self.last_spoken_text:
            return False

        age = (
            time.monotonic()
            - self.last_spoken_at
        )

        if age > SELF_SPEECH_PROTECTION_SECONDS:
            return False

        return TextToSpeech.is_similar_to(
            heard,
            self.last_spoken_text,
            threshold=0.60,
        )

    # -----------------------------------------------------
    # Listening
    # -----------------------------------------------------

    async def listen(self):
        """
        Listen in a background thread so the asyncio loop
        remains responsive.
        """

        self.set_state(
            GrootState.LISTENING
        )

        heard = await asyncio.to_thread(
            self.stt.listen_once
        )

        return heard

    # -----------------------------------------------------
    # Brain
    # -----------------------------------------------------

    async def ask_brain(
        self,
        text: str,
    ) -> str:
        """
        Send the user's request to the Windows brain.
        """

        self.set_state(
            GrootState.THINKING
        )

        print(
            f"[brain] Sending: {text}"
        )

        try:
            reply = await self.brain.send_text(
                text,
                speaker=self.speaker,
            )

        except Exception as exc:
            print(
                f"[brain] ERROR: {exc}"
            )

            return (
                "I'm having trouble reaching "
                "the brain server."
            )

        if not reply:
            return (
                "I didn't get a response "
                "from the brain."
            )

        print(
            f"[brain] Reply: {reply}"
        )

        return reply

    # -----------------------------------------------------
    # Startup
    # -----------------------------------------------------

    async def startup(self):
        """
        Connect to the Windows brain and announce startup.
        """

        print(
            "[main] Starting up Groot..."
        )

        print(
            f"[ws_client] Connecting to "
            f"{self.server_ip}:8765..."
        )

        await self.brain.connect()

        await self.speak(
            "Groot is online. I'm listening."
        )

        self.set_state(
            GrootState.LISTENING
        )

        print(
            "[main] Ready."
        )

        print(
            "[main] Say 'quit', 'exit', "
            "or 'stop listening' to exit."
        )

    # -----------------------------------------------------
    # Main loop
    # -----------------------------------------------------

    async def run(self):
        """
        Main GROOT assistant loop.
        """

        await self.startup()

        try:
            while True:

                # -----------------------------------------
                # LISTEN
                # -----------------------------------------

                heard = await self.listen()

                if not heard:
                    continue

                heard_clean = normalize_command(
                    heard
                )

                print(
                    f"[main] User: {heard_clean}"
                )

                # -----------------------------------------
                # SELF-SPEECH PROTECTION
                # -----------------------------------------

                if self.is_recent_self_speech(
                    heard
                ):
                    print(
                        "[audio] Ignoring speech "
                        "that matches GROOT's "
                        "recent TTS output."
                    )

                    continue

                # -----------------------------------------
                # EXIT COMMAND
                # -----------------------------------------

                if is_exit_command(
                    heard
                ):
                    print(
                        "[main] Exit command detected."
                    )

                    self.set_state(
                        GrootState.SHUTTING_DOWN
                    )

                    await self.speak(
                        "Goodbye."
                    )

                    break

                # -----------------------------------------
                # COMMAND RATE LIMIT
                # -----------------------------------------

                now = time.monotonic()

                if (
                    now - self.last_command_at
                    < COMMAND_COOLDOWN
                ):
                    print(
                        "[main] Command ignored "
                        "(cooldown)."
                    )

                    continue

                self.last_command_at = now

                # -----------------------------------------
                # SEND TO BRAIN
                # -----------------------------------------

                reply = await self.ask_brain(
                    heard
                )

                # -----------------------------------------
                # SPEAK RESPONSE
                # -----------------------------------------

                await self.speak(
                    reply
                )

        except KeyboardInterrupt:
            print(
                "\n[main] Interrupted by user."
            )

        except Exception as exc:
            print(
                f"[main] Fatal error: {exc}"
            )

        finally:
            await self.shutdown()

    # -----------------------------------------------------
    # Shutdown
    # -----------------------------------------------------

    async def shutdown(self):
        """
        Cleanly close the WebSocket.
        """

        self.set_state(
            GrootState.SHUTTING_DOWN
        )

        try:
            await self.brain.close()

        except Exception as exc:
            print(
                f"[main] Brain close error: {exc}"
            )

        print(
            "[main] Shut down cleanly."
        )


# ---------------------------------------------------------
# Entry point
# ---------------------------------------------------------

def parse_args():
    parser = argparse.ArgumentParser(
        description=(
            "Run the Groot voice assistant."
        )
    )

    parser.add_argument(
        "--server",
        required=True,
        help=(
            "IP address of the Windows brain "
            "server, e.g. 192.168.1.13"
        ),
    )

    parser.add_argument(
        "--speaker",
        default=DEFAULT_SPEAKER,
        help=(
            "Speaker identity sent to the brain "
            f"(default: {DEFAULT_SPEAKER})"
        ),
    )

    return parser.parse_args()


async def main():
    args = parse_args()

    groot = Groot(
        server_ip=args.server,
        speaker=args.speaker,
    )

    await groot.run()


if __name__ == "__main__":
    asyncio.run(main())
