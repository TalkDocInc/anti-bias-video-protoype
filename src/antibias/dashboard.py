from __future__ import annotations

import json
import struct
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


class MetricsState:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._metrics: dict[str, Any] = {
            "status": "starting",
            "video": {},
            "audio": {},
            "dropped": 0,
            "audio_level": 0.0,
            "renderer": "",
            "converter": "",
        }
        self._frame: Any = None

    def update(self, **values: Any) -> None:
        with self._lock:
            self._metrics.update(values)

    def update_frame(self, frame: Any) -> None:
        with self._lock:
            self._frame = frame

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._metrics)

    def frame_bmp(self) -> bytes | None:
        with self._lock:
            frame = self._frame
        if frame is None:
            return None
        return rgb_to_bmp(frame)


class DashboardServer:
    def __init__(self, state: MetricsState, port: int) -> None:
        self.state = state
        self.port = port
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> str:
        state = self.state

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return

            def do_GET(self) -> None:  # noqa: N802
                if self.path == "/metrics.json":
                    body = json.dumps(state.snapshot(), sort_keys=True).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if self.path == "/frame.bmp":
                    frame = state.frame_bmp()
                    if frame is None:
                        self.send_response(204)
                        self.end_headers()
                        return
                    self.send_response(200)
                    self.send_header("Content-Type", "image/bmp")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Content-Length", str(len(frame)))
                    self.end_headers()
                    self.wfile.write(frame)
                    return
                body = _dashboard_html().encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self._server = ThreadingHTTPServer(("127.0.0.1", self.port), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, name="dashboard", daemon=True)
        self._thread.start()
        return f"http://127.0.0.1:{self.port}"

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
        if self._thread is not None:
            self._thread.join(timeout=1.0)


def rgb_to_bmp(frame: Any) -> bytes | None:
    try:
        import numpy as np
    except ModuleNotFoundError:
        return None

    array = np.asarray(frame)
    if array.ndim != 3 or array.shape[2] < 3:
        return None
    rgb = array[:, :, :3].astype("uint8", copy=False)
    height, width, _ = rgb.shape
    row_stride = ((width * 3 + 3) // 4) * 4
    pixel_bytes = bytearray(row_stride * height)
    for row in range(height):
        src = rgb[height - row - 1]
        offset = row * row_stride
        bgr = src[:, ::-1].tobytes()
        pixel_bytes[offset : offset + len(bgr)] = bgr

    file_size = 14 + 40 + len(pixel_bytes)
    file_header = b"BM" + struct.pack("<IHHI", file_size, 0, 0, 54)
    dib_header = struct.pack("<IIIHHIIIIII", 40, width, height, 1, 24, 0, len(pixel_bytes), 2835, 2835, 0, 0)
    return file_header + dib_header + bytes(pixel_bytes)


def _dashboard_html() -> str:
    return """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Anti-bias media dashboard</title>
  <style>
    body { margin: 0; font: 14px/1.4 system-ui, sans-serif; background: #101418; color: #eef3f8; }
    main { max-width: 980px; margin: 0 auto; padding: 24px; }
    img { width: 100%; max-width: 640px; aspect-ratio: 4 / 3; background: #202832; display: block; }
    dl { display: grid; grid-template-columns: 180px 1fr; gap: 8px 16px; }
    dt { color: #9fb0c2; }
    dd { margin: 0; }
  </style>
</head>
<body>
<main>
  <img id="frame" alt="latest transformed frame">
  <dl id="metrics"></dl>
</main>
<script>
async function tick() {
  const response = await fetch('/metrics.json', { cache: 'no-store' });
  const data = await response.json();
  const rows = [
    ['status', data.status],
    ['renderer', data.renderer],
    ['converter', data.converter],
    ['video p95', `${Number(data.video.p95_ms || 0).toFixed(1)} ms`],
    ['audio p95', `${Number(data.audio.p95_ms || 0).toFixed(1)} ms`],
    ['audio level', Number(data.audio_level || 0).toFixed(4)],
    ['dropped', data.dropped || 0],
  ];
  document.getElementById('metrics').innerHTML = rows.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join('');
  document.getElementById('frame').src = `/frame.bmp?t=${Date.now()}`;
}
setInterval(tick, 500);
tick();
</script>
</body>
</html>"""
