"""The driver's mode list: what the devices need, within what the driver can report."""

import os
import unittest
import xml.etree.ElementTree as ET

from tests import ROOT

SETTINGS = os.path.join(ROOT, "drivers", "vdd_settings.xml")


class ModeListTest(unittest.TestCase):
    def setUp(self):
        root = ET.parse(SETTINGS).getroot()
        self.sizes = [(int(r.findtext("width")), int(r.findtext("height")))
                      for r in root.find("resolutions")]
        self.rates = root.find("global").findall("g_refresh_rate")

    def test_offers_4_by_3_for_ipad_3_both_ways_up(self):
        for size in ((2048, 1536), (1600, 1200), (1280, 960), (1024, 768), (1536, 2048), (768, 1024)):
            with self.subTest(size=size):
                self.assertIn(size, self.sizes)

    def test_stays_under_the_drivers_mode_limit(self):
        # past about 70 the driver silently creates no monitor (119 failed, 70 worked)
        self.assertLessEqual(len(self.sizes) * len(self.rates), 70)

    def test_lists_landscape_then_portrait_each_largest_first(self):
        landscape = [s for s in self.sizes if s[0] > s[1]]
        portrait = [s for s in self.sizes if s[0] < s[1]]
        self.assertEqual(self.sizes, sorted(landscape, reverse=True) + sorted(portrait, reverse=True))

    def test_lists_no_size_twice(self):
        self.assertEqual(len(self.sizes), len(set(self.sizes)))


if __name__ == "__main__":
    unittest.main()
