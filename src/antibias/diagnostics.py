from __future__ import annotations

import importlib.util
import os
import platform
import sys
from dataclasses import dataclass
from pathlib import Path

from .config import AppConfig


@dataclass(frozen=True)
class CheckResult:
    name: str
    status: str
    detail: str

    @property
    def failed(self) -> bool:
        return self.status == "fail"


def run_doctor(config: AppConfig, root: Path | None = None) -> list[CheckResult]:
    root = root or Path.cwd()
    results: list[CheckResult] = []
    results.extend(_runtime_checks())
    results.extend(_privacy_checks(config))
    results.extend(_dependency_checks())
    results.extend(_device_checks(config))
    results.extend(_model_checks(config))
    results.extend(_asset_checks(config, root))
    return results


def has_failures(results: list[CheckResult]) -> bool:
    return any(result.failed for result in results)


def _runtime_checks() -> list[CheckResult]:
    version_ok = sys.version_info >= (3, 10)
    machine = platform.machine()
    system = platform.system()
    return [
        CheckResult(
            "python",
            "ok" if version_ok else "fail",
            f"{sys.version.split()[0]} detected; Python 3.10+ required",
        ),
        CheckResult(
            "platform",
            "ok" if system == "Darwin" and machine == "arm64" else "warn",
            f"{system} {machine}; prototype target is Apple Silicon macOS",
        ),
    ]


def _privacy_checks(config: AppConfig) -> list[CheckResult]:
    results = [
        CheckResult(
            "media persistence",
            "fail" if config.privacy.persist_media else "ok",
            "raw media persistence is disabled"
            if not config.privacy.persist_media
            else "raw media persistence must stay disabled for v0",
        ),
        CheckResult(
            "demographic inference",
            "fail" if config.privacy.allow_demographic_inference else "ok",
            "demographic inference is disabled"
            if not config.privacy.allow_demographic_inference
            else "demographic inference is out of scope for v0",
        ),
        CheckResult(
            "empathy scoring",
            "fail" if config.privacy.allow_empathy_scoring else "ok",
            "empathy/autism scoring is disabled"
            if not config.privacy.allow_empathy_scoring
            else "empathy/autism scoring is out of scope for v0",
        ),
    ]
    return results


def _dependency_checks() -> list[CheckResult]:
    deps = {
        "numpy": "required for mock media generation and most model adapters",
        "cv2": "required for webcam capture",
        "pyvirtualcam": "required for OBS Virtual Camera output",
        "sounddevice": "required for microphone and BlackHole audio IO",
        "yaml": "optional; built-in config parser covers prototype.yaml",
    }
    results = []
    for module, detail in deps.items():
        found = importlib.util.find_spec(module) is not None
        results.append(
            CheckResult(
                f"python module {module}",
                "ok" if found else "warn",
                detail if found else f"missing; {detail}",
            )
        )
    return results


def _device_checks(config: AppConfig) -> list[CheckResult]:
    results = []
    if importlib.util.find_spec("pyvirtualcam") is None:
        results.append(
            CheckResult(
                "OBS Virtual Camera",
                "warn",
                "pyvirtualcam is missing, so OBS Virtual Camera cannot be verified",
            )
        )
    else:
        results.append(
            CheckResult(
                "OBS Virtual Camera",
                "warn",
                f"will open '{config.video.output_device}' at runtime; start OBS Virtual Camera once before first use",
            )
        )

    if importlib.util.find_spec("sounddevice") is None:
        results.append(
            CheckResult(
                "BlackHole audio",
                "warn",
                "sounddevice is missing, so BlackHole cannot be verified",
            )
        )
        return results

    try:
        import sounddevice as sd  # type: ignore

        devices = sd.query_devices()
        names = [str(device.get("name", "")) for device in devices]
        output_found = any(config.audio.output_device in name for name in names)
        input_found = (
            True
            if config.audio.input_device is None
            else any(config.audio.input_device in name for name in names)
        )
        results.append(
            CheckResult(
                "BlackHole audio",
                "ok" if output_found else "warn",
                f"found output device matching '{config.audio.output_device}'"
                if output_found
                else f"no output device matched '{config.audio.output_device}'",
            )
        )
        results.append(
            CheckResult(
                "microphone input",
                "ok" if input_found else "warn",
                "default input device will be used"
                if config.audio.input_device is None
                else f"input device setting: {config.audio.input_device}",
            )
        )
    except Exception as exc:  # pragma: no cover - depends on host audio stack
        results.append(CheckResult("audio devices", "warn", f"query failed: {exc}"))
    return results


def _model_checks(config: AppConfig) -> list[CheckResult]:
    results = []
    results.append(_external_check("PersonaLive", config.video.external_dir_env, config.video.external_adapter_env))
    results.append(_external_check("Seed-VC", config.audio.external_dir_env, config.audio.external_adapter_env))
    return results


def _external_check(label: str, dir_env: str, adapter_env: str) -> CheckResult:
    directory = os.environ.get(dir_env)
    adapter = os.environ.get(adapter_env)
    if adapter:
        return CheckResult(label, "ok", f"{adapter_env}={adapter}")
    if directory:
        path = Path(directory).expanduser()
        if path.exists():
            return CheckResult(
                label,
                "warn",
                f"{dir_env} exists, but {adapter_env} is unset; fallback adapter will be used",
            )
        return CheckResult(label, "warn", f"{dir_env} points to missing path: {path}")
    return CheckResult(
        label,
        "warn",
        f"{dir_env} and {adapter_env} are unset; mock fallback will be used",
    )


def _asset_checks(config: AppConfig, root: Path) -> list[CheckResult]:
    return [
        _asset_check("neutral avatar", root / config.video.reference_image),
        _asset_check("neutral voice", root / config.audio.reference_voice),
    ]


def _asset_check(name: str, path: Path) -> CheckResult:
    if path.exists():
        return CheckResult(name, "ok", str(path))
    return CheckResult(
        name,
        "warn",
        f"{path} missing; provide this asset before enabling external model adapters",
    )
