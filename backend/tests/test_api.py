"""Offline API smoke tests. Run from backend with python -m unittest discover -s tests."""
import asyncio
import json
import unittest

from app.main import app
from app.routers.api import live_feed, rag_search


class BackendTests(unittest.IsolatedAsyncioTestCase):
    def test_case_retrieval(self):
        self.assertIn("/api/cases/rag", app.openapi()["paths"])
        result = rag_search("瓦斯 煤矿", 1)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["case"].case_id, "C-2011-09")
        self.assertGreater(result[0]["similarity"], 0)

    async def test_first_simulated_event(self):
        response = await live_feed()
        self.assertEqual(response.media_type, "text/event-stream")
        stream = response.body_iterator
        try:
            frame = await asyncio.wait_for(anext(stream), timeout=3)
        finally:
            await stream.aclose()
        self.assertTrue(frame.startswith("data: "))
        self.assertTrue(frame.endswith("\n\n"))
        payload = json.loads(frame.removeprefix("data: "))
        self.assertEqual(payload["ts"], 1)
        self.assertTrue(payload["metrics"])
        self.assertIsInstance(payload["alerts"], list)
