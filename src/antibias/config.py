from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class PrivacyConfig:
    persist_media: bool = False
    allow_demographic_inference: bool = False
    allow_empathy_scoring: bool = False


@dataclass(frozen=True)
class PipelineConfig:
    direction_scope: str = "outgoing_only"
    max_latency_ms: int = 333
    queue_size: int = 3
    allow_mock_fallback: bool = True


@dataclass(frozen=True)
class TargetConfig:
    width: int = 640
    height: int = 480
    fps: int = 30


@dataclass(frozen=True)
class VideoConfig:
    renderer: str = "personalive"
    fallback_renderer: str = "mock"
    camera_index: int = 0
    output_device: str = "OBS Virtual Camera"
    reference_image: str = "assets/reference/neutral_avatar.png"
    external_dir_env: str = "PERSONALIVE_DIR"
    external_adapter_env: str = "ANTIBIAS_PERSONALIVE_ADAPTER"


@dataclass(frozen=True)
class AudioConfig:
    converter: str = "seedvc"
    fallback_converter: str = "privacy_tone"
    input_device: str | None = None
    output_device: str = "BlackHole 2ch"
    sample_rate: int = 48_000
    block_ms: int = 80
    channels: int = 1
    reference_voice: str = "assets/reference/neutral_voice.wav"
    external_dir_env: str = "SEED_VC_DIR"
    external_adapter_env: str = "ANTIBIAS_SEEDVC_ADAPTER"

    @property
    def block_size(self) -> int:
        return max(1, int(self.sample_rate * self.block_ms / 1000))


@dataclass(frozen=True)
class AppConfig:
    privacy: PrivacyConfig = PrivacyConfig()
    pipeline: PipelineConfig = PipelineConfig()
    target: TargetConfig = TargetConfig()
    video: VideoConfig = VideoConfig()
    audio: AudioConfig = AudioConfig()


def load_config(path: str | Path = "configs/prototype.yaml") -> AppConfig:
    config_path = Path(path)
    raw = config_path.read_text(encoding="utf-8")
    data = _load_yaml(raw)
    if not isinstance(data, dict):
        raise ValueError(f"Config root must be a mapping: {config_path}")
    return config_from_mapping(data)


def config_from_mapping(data: dict[str, Any]) -> AppConfig:
    return AppConfig(
        privacy=PrivacyConfig(**_section(data, "privacy")),
        pipeline=PipelineConfig(**_section(data, "pipeline")),
        target=TargetConfig(**_section(data, "target")),
        video=VideoConfig(**_section(data, "video")),
        audio=AudioConfig(**_section(data, "audio")),
    )


def with_runtime_overrides(
    config: AppConfig,
    *,
    force_mock: bool = False,
    max_latency_ms: int | None = None,
) -> AppConfig:
    if not force_mock and max_latency_ms is None:
        return config

    pipeline = config.pipeline
    video = config.video
    audio = config.audio
    if force_mock:
        video = VideoConfig(
            renderer="mock",
            fallback_renderer=video.fallback_renderer,
            camera_index=video.camera_index,
            output_device=video.output_device,
            reference_image=video.reference_image,
            external_dir_env=video.external_dir_env,
            external_adapter_env=video.external_adapter_env,
        )
        audio = AudioConfig(
            converter="privacy_tone",
            fallback_converter=audio.fallback_converter,
            input_device=audio.input_device,
            output_device=audio.output_device,
            sample_rate=audio.sample_rate,
            block_ms=audio.block_ms,
            channels=audio.channels,
            reference_voice=audio.reference_voice,
            external_dir_env=audio.external_dir_env,
            external_adapter_env=audio.external_adapter_env,
        )
    if max_latency_ms is not None:
        pipeline = PipelineConfig(
            direction_scope=pipeline.direction_scope,
            max_latency_ms=max_latency_ms,
            queue_size=pipeline.queue_size,
            allow_mock_fallback=pipeline.allow_mock_fallback,
        )
    return AppConfig(
        privacy=config.privacy,
        pipeline=pipeline,
        target=config.target,
        video=video,
        audio=audio,
    )


def _section(data: dict[str, Any], key: str) -> dict[str, Any]:
    value = data.get(key, {})
    if not isinstance(value, dict):
        raise ValueError(f"Config section must be a mapping: {key}")
    return value


def _load_yaml(raw: str) -> Any:
    try:
        import yaml  # type: ignore

        return yaml.safe_load(raw)
    except ModuleNotFoundError:
        return _load_simple_yaml(raw)


def _load_simple_yaml(raw: str) -> dict[str, Any]:
    root: dict[str, Any] = {}
    stack: list[tuple[int, dict[str, Any]]] = [(0, root)]

    for line_no, line in enumerate(raw.splitlines(), start=1):
        clean = line.split("#", 1)[0].rstrip()
        if not clean.strip():
            continue
        indent = len(clean) - len(clean.lstrip(" "))
        stripped = clean.strip()
        if ":" not in stripped:
            raise ValueError(f"Unsupported YAML line {line_no}: {line!r}")
        key, value = stripped.split(":", 1)
        key = key.strip()
        value = value.strip()
        while stack and indent < stack[-1][0]:
            stack.pop()
        if not stack:
            raise ValueError(f"Invalid indentation at line {line_no}")
        parent = stack[-1][1]
        if value == "":
            child: dict[str, Any] = {}
            parent[key] = child
            stack.append((indent + 2, child))
        else:
            parent[key] = _parse_scalar(value)
    return root


def _parse_scalar(value: str) -> Any:
    if value in {"null", "None", "~"}:
        return None
    if value in {"true", "True"}:
        return True
    if value in {"false", "False"}:
        return False
    if (value.startswith('"') and value.endswith('"')) or (
        value.startswith("'") and value.endswith("'")
    ):
        return value[1:-1]
    try:
        return int(value)
    except ValueError:
        pass
    try:
        return float(value)
    except ValueError:
        return value
