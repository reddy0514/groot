"""
Groot - WebSocket Client

Runs on:
    MacBook

Windows:
    Brain / Ollama / Face Recognition

Mac:
    Camera / Microphone / Speaker / Computer Actions

Architecture:

    Mac
      |
      | WebSocket
      v
    Windows Brain
      |
      | Ollama / Face Recognition
      |
      v
    Mac Action Engine
"""


from __future__ import annotations

import asyncio
import json

import websockets

from actions import (
    open_app,
    open_app_and_type,
    open_textedit_and_type,
    type_text,
    press_key,
    hotkey,
    open_url,
    play_youtube,
    search_web,
    screenshot,
    wait,
)


class BrainClient:

    # ========================================================
    # INITIALIZATION
    # ========================================================

    def __init__(
        self,
        server_ip: str,
        port: int = 8765,
    ):

        self.server_ip = server_ip
        self.port = port

        self.uri = (
            f"ws://{server_ip}:{port}/ws"
        )

        self.ws = None

    # ========================================================
    # CONNECT
    # ========================================================

    async def connect(self):

        if self.ws is not None:

            return

        print(
            f"[ws_client] Connecting to "
            f"{self.uri}"
        )

        self.ws = await websockets.connect(
            self.uri,
            max_size=10 * 1024 * 1024,
            # A tight default keepalive (20s ping_interval /
            # 20s ping_timeout) is easy to blow through on a
            # home Wi-Fi hop between two laptops -- any bit of
            # jitter (firewall/AV packet inspection, a Wi-Fi
            # retransmit, the server's --reload watcher pausing
            # briefly) is enough to trigger a false "keepalive
            # ping timeout" disconnect even when nothing is
            # actually hung. Loosen both sides generously.
            ping_interval=30,
            ping_timeout=60,
        )

        print(
            f"[ws_client] Connected to "
            f"{self.uri}"
        )

    # ========================================================
    # FACE IDENTIFICATION
    # ========================================================

    async def identify_face(
        self,
        image_b64: str,
    ) -> dict:
        """
        Send a face image to Windows.

        IMPORTANT:

        main.py expects a dictionary.

        It uses:

            result.get("status")
            result.get("name")

        Therefore this function MUST return:

        {
            "type": "face_result",
            "status": "recognized",
            "name": "reddy"
        }

        NOT just:

            "reddy"
        """

        if self.ws is None:

            await self.connect()

        payload = {
            "type": "face_identify",
            "image": image_b64,
        }

        try:

            await self.ws.send(
                json.dumps(payload)
            )

        except Exception as exc:

            print(
                "[ws_client] Failed to send "
                f"face image: {exc}"
            )

            return {
                "type": "face_result",
                "status": "error",
                "name": "unknown",
            }

        while True:

            try:

                raw = await self.ws.recv()

                msg = json.loads(
                    raw
                )

            except Exception as exc:

                print(
                    "[ws_client] Failed to "
                    f"receive face result: {exc}"
                )

                return {
                    "type": "face_result",
                    "status": "error",
                    "name": "unknown",
                }

            message_type = msg.get(
                "type"
            )

            # ------------------------------------------------
            # FACE RESULT
            # ------------------------------------------------

            if message_type == "face_result":

                status = msg.get(
                    "status",
                    "unknown",
                )

                name = msg.get(
                    "name",
                    "unknown",
                )

                # Make sure values are strings.
                if not isinstance(
                    status,
                    str,
                ):

                    status = "unknown"

                if not isinstance(
                    name,
                    str,
                ):

                    name = "unknown"

                result = {
                    "type": "face_result",
                    "status": status,
                    "name": name,
                }

                print(
                    "[ws_client] Face result:",
                    result,
                )

                return result

            # ------------------------------------------------
            # ERROR
            # ------------------------------------------------

            if message_type == "error":

                print(
                    "[ws_client] Server face error:",
                    msg.get(
                        "text",
                        "Unknown error",
                    ),
                )

                return {
                    "type": "face_result",
                    "status": "error",
                    "name": "unknown",
                }

            # ------------------------------------------------
            # Ignore unrelated messages
            # ------------------------------------------------

            print(
                "[ws_client] Ignoring message "
                f"during face verification: {msg}"
            )

    # ========================================================
    # SEND USER TEXT
    # ========================================================

    async def send_text(
        self,
        text: str,
        speaker: str = "Praneeth",
    ) -> str:
        """
        Send user speech/text to Windows.

        Windows decides whether the request is:

            normal conversation

        or:

            Mac computer action.

        If Windows sends an action_request,
        this client executes the actions locally
        on the Mac.
        """

        if self.ws is None:

            await self.connect()

        text = str(
            text
        ).strip()

        if not text:

            return ""

        payload = {
            "type": "user_text",
            "text": text,
            "speaker": speaker,
        }

        print(
            f"[ws_client] Sending: {text}"
        )

        try:

            await self.ws.send(
                json.dumps(payload)
            )

        except Exception as exc:

            print(
                "[ws_client] Send error:",
                exc,
            )

            return (
                "I couldn't contact "
                "the Groot brain."
            )

        # ----------------------------------------------------
        # Wait for server response
        # ----------------------------------------------------

        while True:

            try:

                raw = await self.ws.recv()

                msg = json.loads(
                    raw
                )

            except Exception as exc:

                print(
                    "[ws_client] Receive error:",
                    exc,
                )

                return (
                    "I lost connection "
                    "to the Groot brain."
                )

            message_type = msg.get(
                "type"
            )

            # =================================================
            # NORMAL ASSISTANT RESPONSE
            # =================================================

            if message_type == "assistant_text":

                reply = msg.get(
                    "text",
                    "",
                )

                return str(
                    reply
                )

            # =================================================
            # ACTION REQUEST
            # =================================================

            if message_type == "action_request":

                print()
                print(
                    "[ws_client] Windows "
                    "requested Mac actions."
                )

                results = await self.execute_actions(
                    msg
                )

                result_message = {
                    "type": "action_result",
                    "request_id": msg.get(
                        "request_id"
                    ),
                    "results": results,
                }

                print(
                    "[ws_client] Sending "
                    "action results to Windows."
                )

                try:

                    await self.ws.send(
                        json.dumps(
                            result_message
                        )
                    )

                except Exception as exc:

                    print(
                        "[ws_client] Failed to send "
                        f"action results: {exc}"
                    )

                    return (
                        "The Mac action completed, "
                        "but I couldn't report it "
                        "to the Groot brain."
                    )

                # Continue waiting for the
                # final assistant_text.
                continue

            # =================================================
            # ERROR
            # =================================================

            if message_type == "error":

                return (
                    "[server error] "
                    + str(
                        msg.get(
                            "text",
                            "Unknown server error",
                        )
                    )
                )

            # =================================================
            # UNKNOWN MESSAGE
            # =================================================

            print(
                "[ws_client] Ignoring message:",
                msg,
            )

    # ========================================================
    # EXECUTE ACTIONS
    # ========================================================

    async def execute_actions(
        self,
        message: dict,
    ) -> list:
        """
        Execute all actions sent by Windows.
        """

        actions = message.get(
            "actions",
            [],
        )

        if not isinstance(
            actions,
            list,
        ):

            return [
                {
                    "success": False,
                    "message": (
                        "Invalid actions format."
                    ),
                }
            ]

        results = []

        print(
            f"[actions] Received "
            f"{len(actions)} action(s)"
        )

        for index, action in enumerate(
            actions,
            start=1,
        ):

            print()
            print(
                f"[actions] Action {index}:"
            )

            print(
                action
            )

            if not isinstance(
                action,
                dict,
            ):

                results.append({
                    "success": False,
                    "message": (
                        "Action must be "
                        "a dictionary."
                    ),
                })

                continue

            try:

                # ------------------------------------------------
                # execute_action() does real macOS work
                # (subprocess.run, pyautogui, time.sleep) that is
                # entirely synchronous. Running it directly on the
                # event loop blocks the websocket library's
                # internal ping/pong keepalive task -- if any
                # single action stalls even a little (a slow
                # osascript call, a permission dialog, TextEdit's
                # chooser eating a keystroke), the client can't
                # answer the server's ping within ping_timeout and
                # the whole connection gets forcibly dropped
                # (WebSocketDisconnect code 1006).
                #
                # Running it in a thread keeps the event loop free
                # so the connection survives even if one action
                # runs long.
                # ------------------------------------------------

                result = await asyncio.to_thread(
                    self.execute_action,
                    action,
                )

                # Most action functions return a user-readable error instead
                # of raising. Do not report that as successful to the Windows
                # brain, otherwise Groot says an empty document was written.
                result_text = str(result)
                failed = result_text.lower().startswith((
                    "i couldn't",
                    "no ",
                ))

                results.append({
                    "success": not failed,
                    "action": action,
                    "message": result_text,
                })

                print(
                    "[actions] Result:",
                    result,
                )

            except Exception as exc:

                print(
                    "[actions] ERROR:",
                    exc,
                )

                results.append({
                    "success": False,
                    "action": action,
                    "message": str(exc),
                })

        return results

    # ========================================================
    # EXECUTE ONE ACTION
    # ========================================================

    def execute_action(
        self,
        action: dict,
    ) -> str:
        """
        Execute one approved action locally
        on the Mac.

        NOTE: intentionally synchronous -- this is run via
        asyncio.to_thread() by execute_actions() so that macOS
        subprocess/pyautogui calls never block the event loop
        (see the comment at that call site).
        """

        action_type = action.get(
            "type",
            "",
        )

        if not isinstance(
            action_type,
            str,
        ):

            raise ValueError(
                "Action type must be a string."
            )

        action_type = (
            action_type
            .strip()
            .lower()
        )

        # ====================================================
        # OPEN APP
        # ====================================================

        if action_type == "open_app":

            app = action.get(
                "app",
                "",
            )

            if not isinstance(
                app,
                str,
            ):

                raise ValueError(
                    "app must be a string."
                )

            return open_app(
                app
            )

        # ====================================================
        # OPEN APP + TYPE
        # ====================================================

        if action_type == "open_app_and_type":

            app = action.get(
                "app",
                "",
            )

            text = action.get(
                "text",
                "",
            )

            if not isinstance(
                app,
                str,
            ):

                raise ValueError(
                    "app must be a string."
                )

            if not isinstance(
                text,
                str,
            ):

                raise ValueError(
                    "text must be a string."
                )

            return open_app_and_type(
                app,
                text,
            )

        # ====================================================
        # TEXTEDIT + TYPE
        # ====================================================

        if action_type == "open_textedit_and_type":

            text = action.get(
                "text",
                "",
            )

            if not isinstance(
                text,
                str,
            ):

                raise ValueError(
                    "text must be a string."
                )

            return open_textedit_and_type(
                text
            )

        # ====================================================
        # TYPE TEXT
        # ====================================================

        if action_type == "type_text":

            text = action.get(
                "text",
                "",
            )

            if not isinstance(
                text,
                str,
            ):

                raise ValueError(
                    "text must be a string."
                )

            return type_text(
                text
            )

        # ====================================================
        # PRESS KEY
        # ====================================================

        if action_type == "press_key":

            key = action.get(
                "key",
                "",
            )

            if not isinstance(
                key,
                str,
            ):

                raise ValueError(
                    "key must be a string."
                )

            return press_key(
                key
            )

        # ====================================================
        # HOTKEY
        # ====================================================

        if action_type == "hotkey":

            keys = action.get(
                "keys",
                [],
            )

            if not isinstance(
                keys,
                list,
            ):

                raise ValueError(
                    "keys must be a list."
                )

            clean_keys = []

            for key in keys:

                if not isinstance(
                    key,
                    str,
                ):

                    raise ValueError(
                        "Every hotkey must "
                        "be a string."
                    )

                clean_keys.append(
                    key
                )

            return hotkey(
                *clean_keys
            )

        # ====================================================
        # OPEN URL
        # ====================================================

        if action_type == "open_url":

            url = action.get(
                "url",
                "",
            )

            if not isinstance(
                url,
                str,
            ):

                raise ValueError(
                    "url must be a string."
                )

            return open_url(
                url
            )

        # ====================================================
        # SEARCH WEB
        # ====================================================

        if action_type == "search_web":

            query = action.get(
                "query",
                "",
            )

            if not isinstance(
                query,
                str,
            ):

                raise ValueError(
                    "query must be a string."
                )

            return search_web(
                query
            )

        # ====================================================
        # PLAY YOUTUBE
        # ====================================================

        if action_type == "play_youtube":

            query = action.get(
                "query",
                "",
            )

            if not isinstance(
                query,
                str,
            ):

                raise ValueError(
                    "query must be a string."
                )

            return play_youtube(
                query
            )

        # ====================================================
        # SCREENSHOT
        # ====================================================

        if action_type == "screenshot":

            path = action.get(
                "path",
                "~/Desktop/groot_screenshot.png",
            )

            if not isinstance(
                path,
                str,
            ):

                raise ValueError(
                    "path must be a string."
                )

            return screenshot(
                path
            )

        # ====================================================
        # WAIT
        # ====================================================

        if action_type == "wait":

            seconds = action.get(
                "seconds",
                1,
            )

            return wait(
                seconds
            )

        # ====================================================
        # UNKNOWN ACTION
        # ====================================================

        raise ValueError(
            f"Unknown action type: "
            f"{action_type}"
        )

    # ========================================================
    # CLOSE
    # ========================================================

    async def close(self):

        if self.ws is not None:

            print(
                "[ws_client] Closing connection..."
            )

            try:

                await self.ws.close()

            except Exception:
                pass

            self.ws = None


# ============================================================
# MANUAL TEST
# ============================================================

if __name__ == "__main__":

    WINDOWS_IP = "192.168.1.13"

    async def manual_test():

        client = BrainClient(
            WINDOWS_IP
        )

        try:

            await client.connect()

            print()
            print(
                "=" * 60
            )
            print(
                "       GROOT WEBSOCKET MANUAL TEST"
            )
            print(
                "=" * 60
            )
            print()

            print(
                "Connected to Windows brain."
            )

            print(
                "Type 'quit' to exit."
            )

            print()

            while True:

                text = input(
                    "You: "
                ).strip()

                if text.lower() in (
                    "quit",
                    "exit",
                ):

                    break

                if not text:

                    continue

                reply = await client.send_text(
                    text,
                    speaker="Praneeth",
                )

                print(
                    f"Groot: {reply}"
                )

                print()

        except KeyboardInterrupt:

            print(
                "\n[ws_client] Stopped."
            )

        except Exception as exc:

            print(
                "[ws_client] ERROR:",
                exc,
            )

        finally:

            await client.close()

    asyncio.run(
        manual_test()
    )
