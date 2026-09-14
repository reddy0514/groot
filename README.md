# Groot

Groot is a personal assistant split across two machines: a Windows brain
(FastAPI, Ollama, face recognition) and a Mac client (camera, voice, and
approved local actions).

## Run

Install only the dependencies required by the machine you are using:

```powershell
# Windows server
python -m pip install -r requirements-server.txt
.\scripts\start_server.ps1
```

```bash
# Mac client
python3 -m pip install -r requirements-client.txt
cd client && python3 main.py
```

Set `WINDOWS_IP` in `client/main.py` to the Windows machine's LAN address.
The WebSocket protocol uses request IDs: the server can continue receiving
messages while it awaits the Mac's `action_result`, preventing the prior
action-result deadlock.

## Test

```powershell
python -m unittest discover -s tests -v
```
