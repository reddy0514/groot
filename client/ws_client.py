"""
Groot - WebSocket client
Runs on: Mac laptop
Talks to: app.py running on the Windows laptop (the "brain")
"""

import json
import websockets


class BrainClient:
    def __init__(self, server_ip: str, port: int = 8765):
        self.uri = f"ws://{server_ip}:{port}/ws"
        self.ws = None

    async def connect(self):
        self.ws = await websockets.connect(self.uri)
        print(f"[ws_client] connected to {self.uri}")

    async def send_text(self, text: str, speaker: str = "reddy") -> str:
        if self.ws is None:
            await self.connect()

        payload = {"type": "user_text", "text": text, "speaker": speaker}
        await self.ws.send(json.dumps(payload))

        raw = await self.ws.recv()
        msg = json.loads(raw)

        if msg.get("type") == "assistant_text":
            return msg.get("text", "")
        if msg.get("type") == "error":
            return f"[server error] {msg.get('text')}"
        return ""

    async def close(self):
        if self.ws is not None:
            await self.ws.close()