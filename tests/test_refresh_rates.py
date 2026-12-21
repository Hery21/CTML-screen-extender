"""Refresh rates the virtual monitor offers, so the user can pick one in the display settings."""

import os
import unittest
import xml.etree.ElementTree as ET

import linux_screens

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class LinuxRatesTest(unittest.TestCase):
    def test_every_size_is_offered_at_every_rate(self):
        modes = linux_screens.virtual_modes()
        for size in linux_screens.SIZES:
            self.assertEqual(sorted(hz for w, h, hz, _ in modes if (w, h) == size),
                             sorted(linux_screens.REFRESH_RATES))

    def test_the_default_is_the_ipad_size_at_60(self):
        preferred = [m[:3] for m in linux_screens.virtual_modes() if m[3]]
        self.assertEqual(preferred, [(*linux_screens.DEFAULT_SIZE, 60.0)])
        self.assertIn(linux_screens.DEFAULT_SIZE, linux_screens.SIZES)

    def test_sizes_run_landscape_then_portrait_largest_first(self):
        sizes = linux_screens.SIZES
        landscape = [s for s in sizes if s[0] > s[1]]
        portrait = [s for s in sizes if s[1] > s[0]]
        self.assertEqual(sizes, landscape + portrait)  # all landscape first
        for group, long_side in ((landscape, 0), (portrait, 1)):
            short_side = 1 - long_side
            keys = [(-s[long_side], -s[short_side]) for s in group]
            self.assertEqual(keys, sorted(keys))

    def test_30_45_and_60_are_offered(self):
        self.assertEqual(sorted(linux_screens.REFRESH_RATES), [30.0, 45.0, 60.0])


class WindowsDriverRatesTest(unittest.TestCase):
    def setUp(self):
        self.root = ET.parse(os.path.join(ROOT, "drivers", "vdd_settings.xml")).getroot()

    def test_rates_offered_for_every_size(self):
        rates = [int(r.text) for r in self.root.iter("g_refresh_rate")]
        self.assertEqual(rates, [30, 60, 120])

    def test_every_landscape_size_has_its_portrait_twin(self):
        # otherwise turning the iPad on such a size could not turn its screen
        sizes = [(int(r.find("width").text), int(r.find("height").text)) for r in self.root.iter("resolution")]
        for w, h in sizes:
            if w > h:
                self.assertIn((h, w), sizes, f"{w}x{h} has no portrait twin")

    def test_the_driver_is_not_given_more_modes_than_it_can_report(self):
        # Measured: 70 modes (sizes x rates) worked, 119 made the monitor disappear.
        sizes = len(list(self.root.iter("resolution")))
        rates = len(list(self.root.iter("g_refresh_rate")))
        self.assertLessEqual(sizes * rates, 70)


if __name__ == "__main__":
    unittest.main()
