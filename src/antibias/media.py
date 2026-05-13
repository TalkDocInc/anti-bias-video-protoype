from __future__ import annotations

import queue
import statistics
import time
from dataclasses import dataclass, field
from typing import Any


def now_ns() -> int:
    return time.monotonic_ns()


@dataclass(slots=True)
class VideoFrame:
    data: Any
    width: int
    height: int
    timestamp_ns: int = field(default_factory=now_ns)


@dataclass(slots=True)
class AudioChunk:
    samples: Any
    sample_rate: int
    channels: int
    timestamp_ns: int = field(default_factory=now_ns)


class DropOldestQueue:
    """Small realtime queue that preserves recency over completeness."""

    def __init__(self, maxsize: int) -> None:
        self._queue: queue.Queue[Any] = queue.Queue(maxsize=max(1, maxsize))
        self.dropped = 0

    def put(self, item: Any) -> None:
        if self._queue.full():
            try:
                self._queue.get_nowait()
                self.dropped += 1
            except queue.Empty:
                pass
        self._queue.put_nowait(item)

    def get(self, timeout: float | None = None) -> Any:
        return self._queue.get(timeout=timeout)

    def get_nowait(self) -> Any:
        return self._queue.get_nowait()

    def qsize(self) -> int:
        return self._queue.qsize()


class LatencyTracker:
    def __init__(self) -> None:
        self._values_ms: list[float] = []

    def record_from(self, timestamp_ns: int) -> float:
        value = (now_ns() - timestamp_ns) / 1_000_000
        self._values_ms.append(value)
        return value

    def summary(self) -> dict[str, float | int]:
        if not self._values_ms:
            return {"count": 0, "p50_ms": 0.0, "p95_ms": 0.0, "max_ms": 0.0}
        values = sorted(self._values_ms)
        p95_index = min(len(values) - 1, int(len(values) * 0.95))
        return {
            "count": len(values),
            "p50_ms": statistics.median(values),
            "p95_ms": values[p95_index],
            "max_ms": values[-1],
        }
