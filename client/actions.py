"""
Groot - Mac Action Engine

Runs on:
    MacBook

Windows = Brain
MacBook  = Computer being controlled
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
import urllib.parse
import webbrowser

import pyautogui


# ============================================================
# APP ALIASES
# ============================================================

APP_ALIASES = {
    "notepad": "TextEdit",
    "textedit": "TextEdit",
    "text edit": "TextEdit",

    "calculator": "Calculator",
    "calc": "Calculator",

    "chrome": "Google Chrome",
    "google chrome": "Google Chrome",

    "safari": "Safari",

    "vscode": "Visual Studio Code",
    "vs code": "Visual Studio Code",
    "visual studio code": "Visual Studio Code",

    "terminal": "Terminal",
    "finder": "Finder",
    "notes": "Notes",

    "spotify": "Spotify",
    "discord": "Discord",
}


# ============================================================
# RESOLVE APP NAME
# ============================================================

def resolve_app(app_name: str) -> str:

    if not app_name:
        return ""

    requested = app_name.strip().lower()

    return APP_ALIASES.get(
        requested,
        app_name.strip(),
    )


# ============================================================
# ACTIVATE APP
# ============================================================

def activate_app(app_name: str) -> bool:

    app = resolve_app(app_name)

    if not app:
        return False

    print(
        f"[action] Activating {app}..."
    )

    try:

        subprocess.run(
            [
                "open",
                "-a",
                app,
            ],
            check=True,
        )

        time.sleep(1.5)

        # Explicitly bring the app to foreground.
        subprocess.run(
            [
                "osascript",
                "-e",
                f'tell application "{app}" to activate',
            ],
            check=False,
        )

        time.sleep(0.8)

        print(
            f"[action] {app} is active."
        )

        return True

    except Exception as exc:

        print(
            f"[action] Could not activate "
            f"{app}: {exc}"
        )

        return False


# ============================================================
# CREATE NEW TEXTEDIT DOCUMENT
# ============================================================

def create_textedit_document() -> bool:
    """
    Create a real new TextEdit document.

    This fixes the situation where TextEdit opens
    the document/file chooser instead of a blank document.
    """

    print(
        "[action] Creating new TextEdit document..."
    )

    try:

        # First make TextEdit active.
        subprocess.run(
            [
                "osascript",
                "-e",
                'tell application "TextEdit" to activate',
            ],
            check=False,
        )

        time.sleep(1.0)

        # Cmd + N creates a new document.
        pyautogui.hotkey(
            "command",
            "n",
        )

        time.sleep(1.5)

        print(
            "[action] New TextEdit document created."
        )

        return True

    except Exception as exc:

        print(
            "[action] Could not create "
            f"TextEdit document: {exc}"
        )

        return False


# ============================================================
# OPEN APPLICATION
# ============================================================

def open_app(
    app_name: str,
) -> str:

    app = resolve_app(app_name)

    if not app:
        return "No application name was provided."

    if not activate_app(app):

        return (
            f"I couldn't open {app}."
        )

    return (
        f"Opened {app}."
    )


# ============================================================
# COPY TO MAC CLIPBOARD
# ============================================================

def copy_to_clipboard(
    text: str,
) -> bool:

    try:

        process = subprocess.Popen(
            ["pbcopy"],
            stdin=subprocess.PIPE,
        )

        process.communicate(
            text.encode("utf-8")
        )

        if process.returncode != 0:

            print(
                "[action] pbcopy failed."
            )

            return False

        return True

    except Exception as exc:

        print(
            f"[action] Clipboard error: {exc}"
        )

        return False


# ============================================================
# PASTE TEXT
# ============================================================

def paste_text(
    text: str,
) -> str:

    if not text:

        return (
            "There is no text to type."
        )

    print(
        "[action] Copying text..."
    )

    if not copy_to_clipboard(text):

        return (
            "I couldn't copy the text "
            "to the clipboard."
        )

    time.sleep(0.5)

    try:

        print(
            "[action] Pasting text..."
        )

        pyautogui.hotkey(
            "command",
            "v",
        )

        time.sleep(0.5)

        print(
            "[action] Text pasted."
        )

        return "Done."

    except Exception as exc:

        print(
            f"[action] Paste error: {exc}"
        )

        return (
            f"I couldn't paste the text: "
            f"{exc}"
        )


# ============================================================
# WRITE TEXTEDIT DOCUMENT
# ============================================================

def _applescript_string(text: str) -> str:
    """Return *text* as an AppleScript expression, preserving newlines."""

    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")

    def quote(line: str) -> str:
        return '"' + line.replace("\\", "\\\\").replace('"', '\\"') + '"'

    return " & return & ".join(quote(line) for line in lines)


def write_textedit_document(text: str) -> str:
    """Append text using TextEdit's own automation API.

    Unlike Cmd+V, this does not depend on macOS Accessibility permission for
    simulated keyboard events. Automation permission for the terminal/Python
    app may be requested by macOS the first time this runs.
    """

    if not text:
        return "There is no text to write."

    script = (
        'tell application "TextEdit"\n'
        'activate\n'
        'if not (exists front document) then make new document\n'
        'set text of front document to (text of front document & '
        + _applescript_string(text)
        + ')\nend tell'
    )

    try:
        completed = subprocess.run(
            ["osascript", "-e", script],
            check=False,
            capture_output=True,
            text=True,
        )
    except Exception as exc:
        return f"I couldn't write in TextEdit: {exc}"

    if completed.returncode != 0:
        detail = completed.stderr.strip() or "TextEdit automation failed."
        return f"I couldn't write in TextEdit: {detail}"

    return "Text written in TextEdit."


# ============================================================
# TYPE TEXT
# ============================================================

def type_text(
    text: str,
) -> str:

    return paste_text(text)


# ============================================================
# OPEN TEXTEDIT AND TYPE
# ============================================================

def open_textedit_and_type(
    text: str,
) -> str:
    """
    Specifically handles TextEdit.

    1. Open TextEdit
    2. Create a NEW document
    3. Paste text into it
    """

    if not text:

        return (
            "There is no text to write."
        )

    print()
    print(
        "[action] Opening TextEdit..."
    )

    if not activate_app("TextEdit"):

        return (
            "I couldn't open TextEdit."
        )

    # --------------------------------------------------------
    # IMPORTANT:
    # TextEdit may show the document chooser.
    # Cmd+N creates a new blank document.
    # --------------------------------------------------------

    if not create_textedit_document():

        return (
            "I couldn't create a new "
            "TextEdit document."
        )

    # --------------------------------------------------------
    # Make absolutely sure TextEdit is active.
    # --------------------------------------------------------

    subprocess.run(
        [
            "osascript",
            "-e",
            'tell application "TextEdit" to activate',
        ],
        check=False,
    )

    time.sleep(0.7)

    return write_textedit_document(text)


# ============================================================
# OPEN APP AND TYPE
# ============================================================

def open_app_and_type(
    app_name: str,
    text: str,
) -> str:

    if not app_name:

        return (
            "No application specified."
        )

    if not text:

        return (
            "No text specified."
        )

    app = resolve_app(app_name)

    # --------------------------------------------------------
    # TextEdit / Notepad
    # --------------------------------------------------------

    if app == "TextEdit":

        return open_textedit_and_type(
            text
        )

    # --------------------------------------------------------
    # Other applications
    # --------------------------------------------------------

    if not activate_app(app):

        return (
            f"I couldn't open {app}."
        )

    time.sleep(1.0)

    return paste_text(text)


# ============================================================
# PRESS KEY
# ============================================================

def press_key(
    key: str,
) -> str:

    if not key:

        return "No key specified."

    try:

        pyautogui.press(
            key
        )

        return (
            f"Pressed {key}."
        )

    except Exception as exc:

        return (
            f"I couldn't press "
            f"{key}: {exc}"
        )


# ============================================================
# HOTKEY
# ============================================================

def hotkey(
    *keys: str,
) -> str:

    if not keys:

        return "No keys specified."

    try:

        pyautogui.hotkey(
            *keys
        )

        return "Done."

    except Exception as exc:

        return (
            f"Keyboard shortcut failed: "
            f"{exc}"
        )


# ============================================================
# WAIT
# ============================================================

def wait(
    seconds: float = 1.0,
) -> str:

    try:

        seconds = float(seconds)

        seconds = max(
            0.0,
            min(seconds, 10.0),
        )

        time.sleep(seconds)

        return "Done."

    except Exception as exc:

        return (
            f"Wait failed: {exc}"
        )


# ============================================================
# OPEN URL
# ============================================================

def open_url(
    url: str,
) -> str:

    if not url:

        return (
            "No URL was provided."
        )

    try:

        subprocess.run(
            [
                "open",
                url,
            ],
            check=True,
        )

        return (
            "Opened the website."
        )

    except Exception as exc:

        return (
            f"I couldn't open "
            f"the website: {exc}"
        )


# ============================================================
# WEB SEARCH
# ============================================================

def search_web(
    query: str,
) -> str:

    if not query:

        return (
            "There is nothing to search for."
        )

    encoded = urllib.parse.quote_plus(
        query
    )

    url = (
        "https://www.google.com/search?q="
        + encoded
    )

    try:

        subprocess.run(
            [
                "open",
                url,
            ],
            check=True,
        )

        return (
            f"Searching for {query}."
        )

    except Exception as exc:

        return (
            f"I couldn't search for "
            f"{query}: {exc}"
        )


# ============================================================
# PLAY YOUTUBE
# ============================================================

def play_youtube(query: str) -> str:
    """Find the requested video at execution time, then open that result.

    The brain deliberately sends the title rather than inventing a video URL.
    ``yt-dlp`` resolves YouTube's current top search result on the Mac, where
    the browser will play it, so song requests remain accurate as results
    change over time.
    """

    if not query:
        return "No YouTube search was provided."

    try:
        completed = subprocess.run(
            [
                sys.executable,
                "-m",
                "yt_dlp",
                "--no-playlist",
                "--get-id",
                f"ytsearch1:{query}",
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=30,
        )
    except subprocess.TimeoutExpired:
        return "I couldn't find that YouTube video in time."
    except Exception as exc:
        return f"I couldn't search YouTube: {exc}"

    video_id = completed.stdout.strip().splitlines()
    if completed.returncode != 0 or not video_id:
        detail = completed.stderr.strip() or "No matching YouTube video was found."
        return f"I couldn't find that YouTube video: {detail}"

    return open_url(
        "https://www.youtube.com/watch?v="
        + urllib.parse.quote(video_id[0], safe="")
        + "&autoplay=1"
    )


# ============================================================
# SCREENSHOT
# ============================================================

def screenshot(
    path: str = "~/Desktop/groot_screenshot.png",
) -> str:

    try:

        expanded_path = os.path.expanduser(
            path
        )

        subprocess.run(
            [
                "screencapture",
                "-x",
                expanded_path,
            ],
            check=True,
        )

        return (
            f"Screenshot saved to "
            f"{expanded_path}."
        )

    except Exception as exc:

        return (
            f"I couldn't take the "
            f"screenshot: {exc}"
        )


# ============================================================
# TEST
# ============================================================

if __name__ == "__main__":

    print()
    print("=" * 60)
    print("          GROOT MAC ACTION ENGINE")
    print("=" * 60)
    print()

    print(
        "[test] Opening TextEdit and creating "
        "a new document..."
    )

    result = open_textedit_and_type(
        "HELLO GROOT!\n\n"
        "This is a new TextEdit document "
        "created automatically by Groot.\n\n"
        "MacBook automation is working!"
    )

    print()
    print(
        "[result]",
        result,
    )

    print()
    print(
        "[test] Finished."
    )
