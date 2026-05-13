from __future__ import annotations

import argparse
from pathlib import Path

from .config import load_config, with_runtime_overrides
from .diagnostics import has_failures, run_doctor
from .runtime import run_benchmark, run_dry, run_live


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="antibias")
    parser.add_argument("--config", default="configs/prototype.yaml")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("doctor", help="Check local devices, dependencies, privacy flags, and model adapters.")

    run_parser = subparsers.add_parser("run", help="Start live virtual camera and audio output.")
    run_parser.add_argument("--mock", action="store_true", help="Force mock avatar and privacy-tone audio.")
    run_parser.add_argument("--dry-run", action="store_true", help="Run synthetic media without opening devices.")
    run_parser.add_argument("--duration", type=float, default=None, help="Stop after this many seconds.")
    run_parser.add_argument("--dashboard-port", type=int, default=None, help="Serve local metrics and frame preview.")

    benchmark_parser = subparsers.add_parser("benchmark", help="Measure pipeline latency with synthetic media.")
    benchmark_parser.add_argument("--mock", action="store_true", help="Force mock avatar and privacy-tone audio.")
    benchmark_parser.add_argument("--duration", type=float, default=10.0)

    args = parser.parse_args(argv)
    config = load_config(args.config)

    if args.command == "doctor":
        results = run_doctor(config, Path.cwd())
        for result in results:
            print(f"{result.status.upper():5} {result.name}: {result.detail}")
        return 1 if has_failures(results) else 0

    if args.command == "benchmark":
        config = with_runtime_overrides(config, force_mock=args.mock)
        result = run_benchmark(config, args.duration)
        print(f"video_renderer={result.video_renderer}")
        print(f"audio_converter={result.audio_converter}")
        print(
            "video "
            f"count={result.video['count']} "
            f"p50={result.video['p50_ms']:.1f}ms "
            f"p95={result.video['p95_ms']:.1f}ms "
            f"max={result.video['max_ms']:.1f}ms"
        )
        print(
            "audio "
            f"count={result.audio['count']} "
            f"p50={result.audio['p50_ms']:.1f}ms "
            f"p95={result.audio['p95_ms']:.1f}ms "
            f"max={result.audio['max_ms']:.1f}ms"
        )
        print(f"latency_target_met={str(result.met_latency_target).lower()}")
        return 0 if result.met_latency_target else 2

    if args.command == "run":
        config = with_runtime_overrides(config, force_mock=args.mock)
        if args.dry_run:
            run_dry(config, args.duration, args.dashboard_port)
        else:
            run_live(config, args.duration, args.dashboard_port)
        return 0

    parser.error(f"unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
