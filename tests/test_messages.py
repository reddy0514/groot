import asyncio
import unittest

from shared.messages import ActionResultBroker


class ActionResultBrokerTests(unittest.IsolatedAsyncioTestCase):
    async def test_delivers_result_while_request_is_waiting(self):
        broker = ActionResultBroker()
        waiting = asyncio.create_task(broker.wait("request-1", timeout=1))

        await asyncio.sleep(0)
        expected = [{"success": True, "message": "Opened TextEdit."}]
        broker.resolve("request-1", expected)

        self.assertEqual(await waiting, expected)

    async def test_keeps_an_early_result_until_its_waiter_arrives(self):
        broker = ActionResultBroker()
        expected = [{"success": True}]
        broker.resolve("request-2", expected)

        self.assertEqual(await broker.wait("request-2"), expected)

    async def test_returns_none_after_timeout(self):
        broker = ActionResultBroker()

        self.assertIsNone(await broker.wait("request-3", timeout=0.01))
