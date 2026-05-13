from __future__ import annotations

import queue
import threading
import time
from dataclasses import dataclass
from typing import Any

from .adapters import VoiceConverter
from .config import AppConfig
from .converters import create_voice_converter
from .dashboard import DashboardServer, MetricsState
from .media import AudioChunk, DropOldestQueue, LatencyTracker, VideoFrame, now_ns
from .renderers import create_video_renderer


@dataclass(frozen=True)
class BenchmarkResult:
    video: dict[str, float | int]
    audio: dict[str, float | int]
    video_renderer: str
    audio_converter: str
    met_latency_target: bool


def run_benchmark(config: AppConfig, duration_s: float = 10.0) -> BenchmarkResult:
    renderer = create_video_renderer(config)
    converter = create_voice_converter(config)
    video_latency = LatencyTracker()
    audio_latency = LatencyTracker()

    frame_count = max(1, int(config.target.fps * duration_s))
    for index in range(frame_count):
        frame = _synthetic_frame(config, index)
        rendered = renderer.render(frame)
        video_latency.record_from(rendered.timestamp_ns)

    chunk_count = max(1, int(duration_s * 1000 / config.audio.block_ms))
    for index in range(chunk_count):
        chunk = _synthetic_audio_chunk(config, index)
        converted = converter.convert(chunk)
        audio_latency.record_from(converted.timestamp_ns)

    video = video_latency.summary()
    audio = audio_latency.summary()
    p95 = max(float(video["p95_ms"]), float(audio["p95_ms"]))
    return BenchmarkResult(
        video=video,
        audio=audio,
        video_renderer=getattr(renderer, "name", config.video.renderer),
        audio_converter=getattr(converter, "name", config.audio.converter),
        met_latency_target=p95 <= config.pipeline.max_latency_ms,
    )


def run_dry(config: AppConfig, duration_s: float | None = None, dashboard_port: int | None = None) -> None:
    deadline = None if duration_s is None else time.monotonic() + duration_s
    interval = 1.0 / config.target.fps
    renderer = create_video_renderer(config)
    converter = create_voice_converter(config)
    dashboard = _start_dashboard(dashboard_port)
    video_latency = LatencyTracker()
    audio_latency = LatencyTracker()
    frame_index = 0
    audio_index = 0
    next_report = time.monotonic() + 1.0
    print(
        f"dry-run started with renderer={getattr(renderer, 'name', config.video.renderer)} "
        f"converter={getattr(converter, 'name', config.audio.converter)}"
    )
    while deadline is None or time.monotonic() < deadline:
        started = time.monotonic()
        rendered = renderer.render(_synthetic_frame(config, frame_index))
        converted = converter.convert(_synthetic_audio_chunk(config, audio_index))
        video_latency.record_from(rendered.timestamp_ns)
        audio_latency.record_from(converted.timestamp_ns)
        _update_dashboard(
            dashboard,
            status="dry-run",
            renderer=getattr(renderer, "name", config.video.renderer),
            converter=getattr(converter, "name", config.audio.converter),
            video=video_latency.summary(),
            audio=audio_latency.summary(),
            audio_level=_audio_level(converted.samples),
            dropped=0,
            frame=rendered.data,
        )
        frame_index += 1
        audio_index += 1
        if time.monotonic() >= next_report:
            _print_runtime_summary(video_latency, audio_latency, config.pipeline.max_latency_ms)
            next_report = time.monotonic() + 1.0
        sleep_for = max(0.0, interval - (time.monotonic() - started))
        time.sleep(sleep_for)
    _print_runtime_summary(video_latency, audio_latency, config.pipeline.max_latency_ms)
    if dashboard is not None:
        dashboard.stop()


def run_live(config: AppConfig, duration_s: float | None = None, dashboard_port: int | None = None) -> None:
    renderer = create_video_renderer(config)
    converter = create_voice_converter(config)
    audio_engine = SoundDeviceAudioEngine(config, converter)
    video_latency = LatencyTracker()
    dashboard = _start_dashboard(dashboard_port)
    deadline = None if duration_s is None else time.monotonic() + duration_s

    import cv2  # type: ignore
    import pyvirtualcam  # type: ignore

    capture = cv2.VideoCapture(config.video.camera_index)
    try:
        if not capture.isOpened():
            raise RuntimeError(f"Could not open camera index {config.video.camera_index}")
        capture.set(cv2.CAP_PROP_FRAME_WIDTH, config.target.width)
        capture.set(cv2.CAP_PROP_FRAME_HEIGHT, config.target.height)
        capture.set(cv2.CAP_PROP_FPS, config.target.fps)

        audio_engine.start()
        with pyvirtualcam.Camera(
            width=config.target.width,
            height=config.target.height,
            fps=config.target.fps,
            device=config.video.output_device,
        ) as camera:
            print(
                f"live started: video='{config.video.output_device}', "
                f"audio='{config.audio.output_device}'"
            )
            next_report = time.monotonic() + 1.0
            while deadline is None or time.monotonic() < deadline:
                ok, bgr = capture.read()
                if not ok:
                    continue
                bgr = cv2.resize(bgr, (config.target.width, config.target.height))
                rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
                frame = VideoFrame(rgb, config.target.width, config.target.height)
                rendered = renderer.render(frame)
                camera.send(rendered.data if rendered.data is not None else rgb)
                video_latency.record_from(rendered.timestamp_ns)
                _update_dashboard(
                    dashboard,
                    status="live",
                    renderer=getattr(renderer, "name", config.video.renderer),
                    converter=getattr(converter, "name", config.audio.converter),
                    video=video_latency.summary(),
                    audio=audio_engine.latency.summary(),
                    audio_level=audio_engine.last_output_level,
                    dropped=audio_engine.input_queue.dropped + audio_engine.output_queue.dropped,
                    frame=rendered.data if rendered.data is not None else rgb,
                )
                if time.monotonic() >= next_report:
                    _print_runtime_summary(
                        video_latency,
                        audio_engine.latency,
                        config.pipeline.max_latency_ms,
                        audio_engine.input_queue.dropped + audio_engine.output_queue.dropped,
                    )
                    next_report = time.monotonic() + 1.0
                camera.sleep_until_next_frame()
    finally:
        audio_engine.stop()
        capture.release()
        if dashboard is not None:
            dashboard.stop()


class SoundDeviceAudioEngine:
    def __init__(self, config: AppConfig, converter: VoiceConverter) -> None:
        self.config = config
        self.converter = converter
        self.input_queue = DropOldestQueue(config.pipeline.queue_size)
        self.output_queue = DropOldestQueue(config.pipeline.queue_size)
        self.latency = LatencyTracker()
        self._running = threading.Event()
        self._worker: threading.Thread | None = None
        self._input_stream: Any = None
        self._output_stream: Any = None
        self.last_input_level = 0.0
        self.last_output_level = 0.0

    def start(self) -> None:
        import sounddevice as sd  # type: ignore

        self._running.set()
        self._worker = threading.Thread(target=self._convert_loop, name="audio-converter", daemon=True)
        self._worker.start()
        self._input_stream = sd.InputStream(
            device=self.config.audio.input_device,
            channels=self.config.audio.channels,
            samplerate=self.config.audio.sample_rate,
            blocksize=self.config.audio.block_size,
            callback=self._input_callback,
        )
        self._output_stream = sd.OutputStream(
            device=self.config.audio.output_device,
            channels=self.config.audio.channels,
            samplerate=self.config.audio.sample_rate,
            blocksize=self.config.audio.block_size,
            callback=self._output_callback,
        )
        self._input_stream.start()
        self._output_stream.start()

    def stop(self) -> None:
        self._running.clear()
        for stream in (self._input_stream, self._output_stream):
            if stream is not None:
                stream.stop()
                stream.close()
        if self._worker is not None:
            self._worker.join(timeout=1.0)

    def _input_callback(self, indata: Any, frames: int, time_info: Any, status: Any) -> None:
        del frames, time_info, status
        self.input_queue.put(
            AudioChunk(
                indata.copy(),
                sample_rate=self.config.audio.sample_rate,
                channels=self.config.audio.channels,
            )
        )
        self.last_input_level = _audio_level(indata)

    def _output_callback(self, outdata: Any, frames: int, time_info: Any, status: Any) -> None:
        del time_info, status
        try:
            chunk = self.output_queue.get_nowait()
            samples = chunk.samples
            outdata.fill(0)
            limit = min(frames, len(samples))
            outdata[:limit] = samples[:limit]
            self.last_output_level = _audio_level(samples)
            self.latency.record_from(chunk.timestamp_ns)
        except queue.Empty:
            outdata.fill(0)
            self.last_output_level = 0.0

    def _convert_loop(self) -> None:
        while self._running.is_set():
            try:
                chunk = self.input_queue.get(timeout=0.1)
            except queue.Empty:
                continue
            self.output_queue.put(self.converter.convert(chunk))


def _synthetic_frame(config: AppConfig, index: int) -> VideoFrame:
    try:
        import numpy as np
    except ModuleNotFoundError:
        return VideoFrame(None, config.target.width, config.target.height)

    height = config.target.height
    width = config.target.width
    x = np.linspace(0, 1, width, dtype=np.float32)
    y = np.linspace(0, 1, height, dtype=np.float32)[:, None]
    pulse = (index % max(1, config.target.fps)) / max(1, config.target.fps)
    frame = np.zeros((height, width, 3), dtype=np.uint8)
    frame[:, :, 0] = np.uint8((x * 80 + 30) % 255)
    frame[:, :, 1] = np.uint8((y * 90 + 40) % 255)
    frame[:, :, 2] = np.uint8(80 + 40 * pulse)
    return VideoFrame(frame, width, height, timestamp_ns=now_ns())


def _synthetic_audio_chunk(config: AppConfig, index: int) -> AudioChunk:
    try:
        import numpy as np
    except ModuleNotFoundError:
        return AudioChunk(
            [0.0 for _ in range(config.audio.block_size)],
            sample_rate=config.audio.sample_rate,
            channels=config.audio.channels,
            timestamp_ns=now_ns(),
        )

    n = config.audio.block_size
    t = (np.arange(n) + index * n) / config.audio.sample_rate
    carrier = np.sin(2 * np.pi * 220 * t)
    envelope = 0.04 + 0.02 * np.sin(2 * np.pi * 2.4 * t)
    mono = (carrier * envelope).astype("float32")
    if config.audio.channels > 1:
        samples = np.repeat(mono[:, None], config.audio.channels, axis=1)
    else:
        samples = mono[:, None]
    return AudioChunk(samples, config.audio.sample_rate, config.audio.channels, timestamp_ns=now_ns())


def _print_runtime_summary(
    video_latency: LatencyTracker,
    audio_latency: LatencyTracker,
    max_latency_ms: int,
    dropped: int = 0,
) -> None:
    video = video_latency.summary()
    audio = audio_latency.summary()
    p95 = max(float(video["p95_ms"]), float(audio["p95_ms"]))
    status = "ok" if p95 <= max_latency_ms else "slow"
    print(
        f"{status}: video_p95={video['p95_ms']:.1f}ms "
        f"audio_p95={audio['p95_ms']:.1f}ms target={max_latency_ms}ms dropped={dropped}"
    )


def _start_dashboard(port: int | None) -> DashboardServer | None:
    if port is None:
        return None
    state = MetricsState()
    server = DashboardServer(state, port)
    url = server.start()
    print(f"dashboard={url}")
    return server


def _update_dashboard(
    dashboard: DashboardServer | None,
    *,
    status: str,
    renderer: str,
    converter: str,
    video: dict[str, float | int],
    audio: dict[str, float | int],
    audio_level: float,
    dropped: int,
    frame: Any,
) -> None:
    if dashboard is None:
        return
    dashboard.state.update(
        status=status,
        renderer=renderer,
        converter=converter,
        video=video,
        audio=audio,
        audio_level=audio_level,
        dropped=dropped,
    )
    dashboard.state.update_frame(frame)


def _audio_level(samples: Any) -> float:
    try:
        import numpy as np
    except ModuleNotFoundError:
        return 0.0
    array = np.asarray(samples)
    if array.size == 0:
        return 0.0
    return float(np.sqrt(np.mean(np.square(array.astype("float32")))))
