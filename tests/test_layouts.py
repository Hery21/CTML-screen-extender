"""Layout memory: one layout per device serial, surviving old and broken files."""

import json
import os
import tempfile
import unittest
from unittest import mock

import layouts

L = {"x": 1920, "y": 0, "width": 1280, "height": 720, "hz": 60}


class LayoutTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "vdd_mode.json")
        patcher = mock.patch.object(layouts, "_MODE_FILE", self.path)
        patcher.start()
        self.addCleanup(patcher.stop)

    def write(self, text):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(text)

    def test_layouts_round_trip_by_serial(self):
        layouts.save_layouts({"a": L})
        self.assertEqual(layouts.load_layouts(), {"a": L})

    def test_old_single_layout_file_is_kept(self):
        self.write(json.dumps(L))
        self.assertEqual(layouts.load_layouts(), {"": L})

    def test_missing_or_corrupt_file_is_empty(self):
        self.assertEqual(layouts.load_layouts(), {})
        for text in ("{oops", "[1]", '{"a": 5}', '{"a": {"x": 1}}', '{"x": 1}',
                     '{"a": {"x": "left", "y": 0, "width": 1, "height": 1}}'):
            with self.subTest(text=text):
                self.write(text)
                self.assertEqual(layouts.load_layouts(), {})


if __name__ == "__main__":
    unittest.main()


class DataDirTest(unittest.TestCase):
    def test_an_installed_windows_copy_uses_local_app_data(self):
        env = {"LOCALAPPDATA": "C:/Users/me/AppData/Local"}
        self.assertEqual(layouts.data_dir(True, "C:/Program Files/CTML", env, lambda p: False),
                         os.path.join("C:/Users/me/AppData/Local", "iDeviceScreenExtender"))

    def test_a_source_folder_you_can_write_to_keeps_its_data(self):
        self.assertEqual(layouts.data_dir(False, "/home/me/CTML", {}, lambda p: True), "/home/me/CTML")

    def test_a_read_only_install_such_as_the_deb_uses_the_state_folder(self):
        self.assertEqual(layouts.data_dir(False, "/usr/lib/ctml", {"HOME": "/home/me"}, lambda p: False),
                         "/home/me/.local/state/ctml")
        self.assertEqual(layouts.data_dir(False, "/usr/lib/ctml",
                                          {"HOME": "/home/me", "XDG_STATE_HOME": "/s"}, lambda p: False),
                         "/s/ctml")
