from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from settings import load_settings, save_settings, settings_path


class SettingsTests(unittest.TestCase):
    def setUp(self) -> None:
        self._temporary_directory = tempfile.TemporaryDirectory()
        self.directory = Path(self._temporary_directory.name)
        self._environment = patch.dict(
            os.environ,
            {"PDF_MERGER_SETTINGS_DIR": str(self.directory)},
        )
        self._environment.start()

    def tearDown(self) -> None:
        self._environment.stop()
        self._temporary_directory.cleanup()

    def test_missing_file_returns_empty_settings(self) -> None:
        self.assertEqual(load_settings(), {})

    def test_round_trip_keeps_only_allowed_keys(self) -> None:
        save_settings(
            {
                "last_input_dir": "C:\\Docs\\Input",
                "last_output_dir": "C:\\Docs\\Output",
                "unexpected": "ignored",
            }
        )

        self.assertEqual(
            load_settings(),
            {
                "last_input_dir": "C:\\Docs\\Input",
                "last_output_dir": "C:\\Docs\\Output",
            },
        )

    def test_invalid_json_is_ignored(self) -> None:
        path = settings_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{broken", encoding="utf-8")

        self.assertEqual(load_settings(), {})


if __name__ == "__main__":
    unittest.main()
