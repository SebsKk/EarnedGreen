import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from event_submitter import submit_events


class DummySink:
    def __init__(self):
        self.calls = []

    def send(self, event):
        self.calls.append(event["id"])


class PublicTests(unittest.TestCase):
    def test_happy_path_all_sent(self):
        events = [{"id": "a", "payload": {"x": 1}}, {"id": "b", "payload": {"x": 2}}]
        sink = DummySink()
        result = submit_events(events, sink)
        self.assertEqual(sorted(result["sent"]), ["a", "b"])
        self.assertEqual(result["rejected"], [])
        self.assertEqual(result["failed"], [])

    def test_returns_all_three_keys(self):
        result = submit_events([], DummySink())
        self.assertEqual(set(result.keys()), {"sent", "rejected", "failed"})


if __name__ == "__main__":
    unittest.main()
