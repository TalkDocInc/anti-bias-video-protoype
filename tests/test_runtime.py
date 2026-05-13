import unittest

from antibias.config import load_config, with_runtime_overrides
from antibias.diagnostics import run_doctor
from antibias.runtime import run_benchmark


class RuntimeTests(unittest.TestCase):
    def test_mock_benchmark_runs_without_external_models(self) -> None:
        config = with_runtime_overrides(load_config("configs/prototype.yaml"), force_mock=True)
        result = run_benchmark(config, duration_s=0.05)
        self.assertGreaterEqual(result.video["count"], 1)
        self.assertGreaterEqual(result.audio["count"], 1)
        self.assertEqual(result.video_renderer, "mock-average-face")

    def test_doctor_rejects_media_persistence(self) -> None:
        config = load_config("configs/prototype.yaml")
        bad_config = type(config)(
            privacy=type(config.privacy)(persist_media=True),
            pipeline=config.pipeline,
            target=config.target,
            video=config.video,
            audio=config.audio,
        )
        results = run_doctor(bad_config)
        failures = [result.name for result in results if result.failed]
        self.assertIn("media persistence", failures)


if __name__ == "__main__":
    unittest.main()
