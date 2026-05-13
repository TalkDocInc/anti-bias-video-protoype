import unittest

from antibias.media import DropOldestQueue, LatencyTracker, now_ns


class MediaTests(unittest.TestCase):
    def test_drop_oldest_queue_prefers_recent_items(self) -> None:
        queue = DropOldestQueue(maxsize=1)
        queue.put("old")
        queue.put("new")
        self.assertEqual(queue.dropped, 1)
        self.assertEqual(queue.get_nowait(), "new")

    def test_latency_tracker_reports_values(self) -> None:
        tracker = LatencyTracker()
        tracker.record_from(now_ns())
        summary = tracker.summary()
        self.assertEqual(summary["count"], 1)
        self.assertGreaterEqual(summary["p95_ms"], 0.0)


if __name__ == "__main__":
    unittest.main()
