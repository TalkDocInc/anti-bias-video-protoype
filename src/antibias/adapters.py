from __future__ import annotations

import importlib
from dataclasses import dataclass
from typing import Any, Protocol

from .config import AppConfig
from .media import AudioChunk, VideoFrame


class AdapterUnavailable(RuntimeError):
    pass


@dataclass(frozen=True)
class AdapterStatus:
    name: str
    ready: bool
    detail: str
    degraded: bool = False


class VideoAvatarRenderer(Protocol):
    name: str

    def render(self, frame: VideoFrame) -> VideoFrame:
        ...


class VoiceConverter(Protocol):
    name: str

    def convert(self, chunk: AudioChunk) -> AudioChunk:
        ...


def import_factory(module_name: str, factory_name: str) -> Any:
    module = importlib.import_module(module_name)
    try:
        return getattr(module, factory_name)
    except AttributeError as exc:
        raise AdapterUnavailable(
            f"{module_name} does not expose {factory_name}()"
        ) from exc


def adapter_payload(config: AppConfig) -> dict[str, Any]:
    return {
        "target": {
            "width": config.target.width,
            "height": config.target.height,
            "fps": config.target.fps,
        },
        "privacy": {
            "persist_media": config.privacy.persist_media,
            "allow_demographic_inference": config.privacy.allow_demographic_inference,
            "allow_empathy_scoring": config.privacy.allow_empathy_scoring,
        },
        "video": config.video.__dict__,
        "audio": config.audio.__dict__,
    }
