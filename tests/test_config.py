from pathlib import Path
import unittest

from antibias.config import config_from_mapping, load_config, with_runtime_overrides


class ConfigTests(unittest.TestCase):
    def test_loads_prototype_config(self) -> None:
        config = load_config(Path("configs/prototype.yaml"))
        self.assertEqual(config.pipeline.direction_scope, "outgoing_only")
        self.assertEqual(config.pipeline.max_latency_ms, 333)
        self.assertEqual(config.target.width, 640)
        self.assertEqual(config.video.renderer, "personalive")
        self.assertEqual(config.audio.converter, "seedvc")

    def test_force_mock_overrides_external_models(self) -> None:
        config = with_runtime_overrides(load_config("configs/prototype.yaml"), force_mock=True)
        self.assertEqual(config.video.renderer, "mock")
        self.assertEqual(config.audio.converter, "privacy_tone")

    def test_config_from_mapping_defaults_missing_sections(self) -> None:
        config = config_from_mapping({})
        self.assertEqual(config.target.fps, 30)
        self.assertFalse(config.privacy.persist_media)


if __name__ == "__main__":
    unittest.main()
