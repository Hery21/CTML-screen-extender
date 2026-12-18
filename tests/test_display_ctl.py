"""Layout memory: one layout per device serial, surviving old and broken files."""

import json
import os
import tempfile
import unittest
from unittest import mock

import display_ctl

L = {"x": 1920, "y": 0, "width": 1280, "height": 720, "hz": 60}


class LayoutTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "vdd_mode.json")
        patcher = mock.patch.object(display_ctl, "_MODE_FILE", self.path)
        patcher.start()
        self.addCleanup(patcher.stop)

    def write(self, text):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(text)

    def test_layouts_round_trip_by_serial(self):
        display_ctl.save_layouts({"a": L})
        self.assertEqual(display_ctl.load_layouts(), {"a": L})

    def test_old_single_layout_file_is_kept(self):
        self.write(json.dumps(L))
        self.assertEqual(display_ctl.load_layouts(), {"": L})

    def test_missing_or_corrupt_file_is_empty(self):
        self.assertEqual(display_ctl.load_layouts(), {})
        for text in ("{oops", "[1]", '{"a": 5}', '{"a": {"x": 1}}', '{"x": 1}',
                     '{"a": {"x": "left", "y": 0, "width": 1, "height": 1}}'):
            with self.subTest(text=text):
                self.write(text)
                self.assertEqual(display_ctl.load_layouts(), {})


if __name__ == "__main__":
    unittest.main()
