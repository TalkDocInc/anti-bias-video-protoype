from __future__ import annotations

import os
import sys
from pathlib import Path

from .adapters import AdapterUnavailable, VideoAvatarRenderer, adapter_payload, import_factory
from .config import AppConfig
from .media import VideoFrame


class MockAverageFaceRenderer:
    name = "mock-average-face"

    def render(self, frame: VideoFrame) -> VideoFrame:
        try:
            import numpy as np
        except ModuleNotFoundError:
            return frame

        height = frame.height
        width = frame.width
        y, x = np.ogrid[:height, :width]
        output = np.zeros((height, width, 3), dtype=np.uint8)
        output[:, :, :] = (38, 42, 48)

        cx = width / 2
        cy = height * 0.48
        rx = width * 0.23
        ry = height * 0.31
        face = ((x - cx) ** 2 / rx**2 + (y - cy) ** 2 / ry**2) <= 1.0
        output[face] = (181, 158, 135)

        eye_y = int(height * 0.42)
        for eye_x in (int(width * 0.43), int(width * 0.57)):
            eye = ((x - eye_x) ** 2 / (width * 0.028) ** 2 + (y - eye_y) ** 2 / (height * 0.018) ** 2) <= 1.0
            output[eye] = (24, 29, 35)

        mouth_y = int(height * 0.59)
        mouth = ((x - cx) ** 2 / (width * 0.08) ** 2 + (y - mouth_y) ** 2 / (height * 0.018) ** 2) <= 1.0
        output[mouth] = (75, 46, 51)

        # The mock renderer intentionally avoids copying source identity.
        return VideoFrame(output, width=width, height=height, timestamp_ns=frame.timestamp_ns)


class ExternalModuleVideoRenderer:
    def __init__(self, config: AppConfig, module_name: str) -> None:
        factory = import_factory(module_name, "create_renderer")
        self._delegate: VideoAvatarRenderer = factory(adapter_payload(config))
        self.name = getattr(self._delegate, "name", module_name)

    def render(self, frame: VideoFrame) -> VideoFrame:
        return self._delegate.render(frame)


def create_video_renderer(config: AppConfig) -> VideoAvatarRenderer:
    renderer = config.video.renderer.lower()
    if renderer == "mock":
        return MockAverageFaceRenderer()
    if renderer != "personalive":
        raise AdapterUnavailable(f"Unknown video renderer: {config.video.renderer}")

    try:
        return _create_personalive_renderer(config)
    except AdapterUnavailable:
        if config.pipeline.allow_mock_fallback and config.video.fallback_renderer == "mock":
            return MockAverageFaceRenderer()
        raise


def _create_personalive_renderer(config: AppConfig) -> VideoAvatarRenderer:
    module_name = os.environ.get(config.video.external_adapter_env)
    if module_name:
        return ExternalModuleVideoRenderer(config, module_name)

    external_dir = os.environ.get(config.video.external_dir_env)
    if external_dir:
        path = Path(external_dir).expanduser().resolve()
        if not path.exists():
            raise AdapterUnavailable(
                f"{config.video.external_dir_env} points to a missing path: {path}"
            )
        if str(path) not in sys.path:
            sys.path.insert(0, str(path))
        raise AdapterUnavailable(
            "PersonaLive is present, but no stable direct renderer is configured. "
            f"Set {config.video.external_adapter_env} to a module exposing create_renderer(payload)."
        )

    raise AdapterUnavailable(
        f"Set {config.video.external_dir_env} and {config.video.external_adapter_env} "
        "to enable PersonaLive rendering."
    )
