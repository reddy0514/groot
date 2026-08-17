"""
Groot Audio System
Runs on: Mac

Provides:
    SpeechToText  -> microphone -> text
    TextToSpeech  -> macOS `say` -> speaker

Designed to reduce GROOT hearing its own voice.
"""

from __future__ import annotations

import re
import subprocess
import threading
import time
from difflib import SequenceMatcher
from typing import Optional

import speech_recognition as sr


class SpeechToText:
    """
    Speech recognition for GROOT.

    Important anti-self-hearing features:
      - microphone is opened only while listening
      - ambient noise calibration happens once
      - short phrases are detected cleanly
      - timeouts prevent hanging forever
      - transcripts can be compared against recent TTS output
    """

    def __init__(
        self,
        energy_threshold: int | None = None,
        pause_threshold: float = 0.8,
        phrase_threshold: float = 0.25,
        non_speaking_duration: float = 0.5,
        listen_timeout: float = 5.0,
        phrase_time_limit: float = 10.0,
    ):
        self.recognizer = sr.Recognizer()

        # SpeechRecognition tuning
        self.recognizer.pause_threshold = pause_threshold
        self.recognizer.phrase_threshold = phrase_threshold
        self.recognizer.non_speaking_duration = non_speaking_duration

        self.listen_timeout = listen_timeout
        self.phrase_time_limit = phrase_time_limit

        # If manually supplied, don't use dynamic calibration.
        if energy_threshold is not None:
            self.recognizer.energy_threshold = energy_threshold
            self.recognizer.dynamic_energy_threshold = False
        else:
            self.recognizer.dynamic_energy_threshold = True

        self._lock = threading.Lock()

        print("[audio] Initializing microphone...")

        # Calibrate once.
        with sr.Microphone() as source:
            print(
                "[audio] Calibrating for ambient noise... "
                "(stay quiet for a second)"
            )

            self.recognizer.adjust_for_ambient_noise(
                source,
                duration=1.0,
            )

        print(
            "[audio] Calibrated. Energy threshold: "
            f"{self.recognizer.energy_threshold:.0f}"
        )

        # Keep the calibrated threshold stable while running.
        self.recognizer.dynamic_energy_threshold = False

    def listen_once(self) -> Optional[str]:
        """
        Listen for one user phrase.

        Returns:
            recognized text
            None if nobody spoke / recognition failed
        """

        with self._lock:
            try:
                print("[audio] Listening...")

                # IMPORTANT:
                # The microphone is opened only here.
                # When this function returns, the microphone is released.
                with sr.Microphone() as source:

                    audio = self.recognizer.listen(
                        source,
                        timeout=self.listen_timeout,
                        phrase_time_limit=self.phrase_time_limit,
                    )

                print("[audio] Processing speech...")

                try:
                    text = self.recognizer.recognize_google(audio)
                except sr.UnknownValueError:
                    print("[audio] Could not understand audio.")
                    return None
                except sr.RequestError as exc:
                    print(f"[audio] Speech recognition service error: {exc}")
                    return None

                text = text.strip()

                if not text:
                    return None

                print(f"[audio] Heard: {text}")

                return text

            except sr.WaitTimeoutError:
                # Nobody started speaking.
                return None

            except Exception as exc:
                print(f"[audio] Microphone error: {exc}")
                return None


class TextToSpeech:
    """
    macOS text-to-speech.

    Uses the native macOS `say` command.

    The important property is that `say()` BLOCKS until macOS
    finishes speaking. Therefore the main loop does not start
    listening while GROOT is still talking.
    """

    def __init__(self, voice: str = "Samantha", rate: int = 185):
        self.voice = voice
        self.rate = rate

        self._lock = threading.Lock()

        print(f"[audio] Using voice: {self.voice}")

    def say(self, text: str) -> None:
        """
        Speak text and wait until speaking is completely finished.
        """

        if not text:
            return

        text = str(text).strip()

        if not text:
            return

        print(f"[audio] Speaking: {text}")

        with self._lock:
            try:
                subprocess.run(
                    [
                        "say",
                        "-v",
                        self.voice,
                        "-r",
                        str(self.rate),
                        text,
                    ],
                    check=False,
                )

            except FileNotFoundError:
                print(
                    "[audio] ERROR: macOS 'say' command was not found."
                )

            except Exception as exc:
                print(f"[audio] TTS error: {exc}")

    @staticmethod
    def normalize(text: str) -> str:
        """
        Normalize text for comparison.
        """

        text = text.lower()

        text = re.sub(
            r"[^a-z0-9\s]",
            " ",
            text,
        )

        text = re.sub(
            r"\s+",
            " ",
            text,
        )

        return text.strip()

    @classmethod
    def is_similar_to(
        cls,
        heard: str,
        spoken: str,
        threshold: float = 0.65,
    ) -> bool:
        """
        Detect whether recognized input is probably something
        GROOT itself just said.

        This is an additional safety layer.

        Example:

            GROOT says:
                "The square root of 144 is 12."

            microphone hears:
                "The square root of 144 is 12."

        We reject the second input.
        """

        if not heard or not spoken:
            return False

        a = cls.normalize(heard)
        b = cls.normalize(spoken)

        if not a or not b:
            return False

        # Exact match is definitely self-speech.
        if a == b:
            return True

        similarity = SequenceMatcher(
            None,
            a,
            b,
        ).ratio()

        return similarity >= threshold


class AudioSystem:
    """
    Optional wrapper around STT + TTS.

    This isn't required by main.py, but makes it easier to
    expand the audio system later.
    """

    def __init__(
        self,
        voice: str = "Samantha",
    ):
        self.stt = SpeechToText()
        self.tts = TextToSpeech(
            voice=voice,
        )

        self.last_spoken_text = ""
        self.last_spoken_time = 0.0

    def speak(self, text: str) -> None:
        self.last_spoken_text = text
        self.last_spoken_time = time.monotonic()

        self.tts.say(text)

    def is_probably_self_speech(
        self,
        heard: str,
        ttl: float = 4.0,
    ) -> bool:
        """
        Check whether the heard phrase is probably GROOT's
        recently spoken phrase.
        """

        if not self.last_spoken_text:
            return False

        age = time.monotonic() - self.last_spoken_time

        if age > ttl:
            return False

        return self.tts.is_similar_to(
            heard,
            self.last_spoken_text,
        )
