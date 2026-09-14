"""Small, dependency-free helpers for Groot's WebSocket protocol."""

from __future__ import annotations

import asyncio


class ActionResultBroker:
    """Route action results for one WebSocket connection by request ID.

    The WebSocket receiver owns reads from the connection. Request handlers
    wait here instead, allowing ``action_result`` messages to be received and
    delivered while the original command is still in progress.
    """

    def __init__(self) -> None:
        self._waiters: dict[str, asyncio.Future] = {}
        self._early_results: dict[str, list] = {}

    async def wait(self, request_id: str, timeout: float = 60.0):
        early_result = self._early_results.pop(request_id, None)
        if early_result is not None:
            return early_result

        future = asyncio.get_running_loop().create_future()
        self._waiters[request_id] = future

        # A very fast client could respond between the initial lookup and
        # waiter registration.
        early_result = self._early_results.pop(request_id, None)
        if early_result is not None and not future.done():
            future.set_result(early_result)

        try:
            return await asyncio.wait_for(future, timeout=timeout)
        except asyncio.TimeoutError:
            return None
        finally:
            self._waiters.pop(request_id, None)

    def resolve(self, request_id: str, results: list) -> None:
        future = self._waiters.get(request_id)
        if future is not None and not future.done():
            future.set_result(results)
        else:
            self._early_results[request_id] = results
