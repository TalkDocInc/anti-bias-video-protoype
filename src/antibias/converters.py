from __future__ import annotations

import math
import os
import sys
from pathlib import Path

from .adapters import AdapterUnavailable, VoiceConverter, adapter_payload, import_factory
from .config import AppConfig
from .media import AudioChunk


class PassThroughVoiceConverter:
    name = "passthrough"

    def convert(self, chunk: AudioChunk) -> AudioChunk:
        return chunk


class PrivacyToneVoiceConverter:
    """Privacy-preserving mock: keeps energy envelope, drops lexical content."""

    name = "privacy-tone"

    def __init__(self, frequency_hz: float = 170.0) -> None:
        self._frequency_hz = frequency_hz
        self._phase = 0.0

    def convert(self, chunk: AudioChunk) -> AudioChunk:
        try:
            import numpy as np
        except ModuleNotFoundError:
            return chunk

        samples = np.asarray(chunk.samples)
        if samples.size == 0:
            return chunk

        mono = samples[:, 0] if samples.ndim > 1 else samples
        rms = float(np.sqrt(np.mean(np.square(mono.astype(np.float32)))))
        amplitude = min(0.35, max(0.02, rms * 1.25))
        n = mono.shape[0]
        phase_step = 2 * math.pi * self._frequency_hz / chunk.sample_rate
        phases = self._phase + phase_step * np.arange(n)
        tone = np.sin(phases) * amplitude
        self._phase = float((phases[-1] + phase_step) % (2 * math.pi))
        if samples.ndim > 1:
            tone = np.repeat(tone[:, None], samples.shape[1], axis=1)
        return AudioChunk(
            tone.astype(samples.dtype, copy=False),
            sample_rate=chunk.sample_rate,
            channels=chunk.channels,
            timestamp_ns=chunk.timestamp_ns,
        )


class ExternalModuleVoiceConverter:
    def __init__(self, config: AppConfig, module_name: str) -> None:
        factory = import_factory(module_name, "create_converter")
        self._delegate: VoiceConverter = factory(adapter_payload(config))
        self.name = getattr(self._delegate, "name", module_name)

    def convert(self, chunk: AudioChunk) -> AudioChunk:
        return self._delegate.convert(chunk)


def create_voice_converter(config: AppConfig) -> VoiceConverter:
    converter = config.audio.converter.lower()
    if converter == "passthrough":
        return PassThroughVoiceConverter()
    if converter == "privacy_tone":
        return PrivacyToneVoiceConverter()
    if converter != "seedvc":
        raise AdapterUnavailable(f"Unknown audio converter: {config.audio.converter}")

    try:
        return _create_seedvc_converter(config)
    except AdapterUnavailable:
        if config.pipeline.allow_mock_fallback:
            if config.audio.fallback_converter == "privacy_tone":
                return PrivacyToneVoiceConverter()
            if config.audio.fallback_converter == "passthrough":
                return PassThroughVoiceConverter()
        raise


def _create_seedvc_converter(config: AppConfig) -> VoiceConverter:
    module_name = os.environ.get(config.audio.external_adapter_env)
    if module_name:
        return ExternalModuleVoiceConverter(config, module_name)

    external_dir = os.environ.get(config.audio.external_dir_env)
    if external_dir:
        path = Path(external_dir).expanduser().resolve()
        if not path.exists():
            raise AdapterUnavailable(
                f"{config.audio.external_dir_env} points to a missing path: {path}"
            )
        if str(path) not in sys.path:
            sys.path.insert(0, str(path))
        raise AdapterUnavailable(
            "Seed-VC is present, but no stable direct converter is configured. "
            f"Set {config.audio.external_adapter_env} to a module exposing create_converter(payload)."
        )

    raise AdapterUnavailable(
        f"Set {config.audio.external_dir_env} and {config.audio.external_adapter_env} "
        "to enable Seed-VC conversion."
    )
