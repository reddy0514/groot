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


if __name__ == "__main__":
    # Quick manual test -- only runs when you execute this file directly,
    # e.g. `python3 ws_client.py`. Does NOT run when this file is imported
    # by main.py later.
    import asyncio

    WINDOWS_IP = "192.168.1.13"

    async def _test():
        client = BrainClient(WINDOWS_IP)
        await client.connect()
        print("Connected! Type a message (or 'quit' to exit).")

        while True:
            text = input("You: ")
            if text.lower() in ("quit", "exit"):
                break
            reply = await client.send_text(text, speaker="reddy")
            print(f"Groot: {reply}")

        await client.close()

    asyncio.run(_test())