"""The tray icon shows connection state on top of the CTML artwork."""

import unittest

import app_icon


class AppIconTest(unittest.TestCase):
    def test_every_state_renders_at_tray_and_installer_sizes(self):
        for state in app_icon.STATES:
            for size in (16, 32, 256):
                with self.subTest(state=state, size=size):
                    self.assertEqual(app_icon.draw(state, size).size, (size, size))

    def test_waiting_is_grey_and_connected_is_colour(self):
        def colourful(img):
            return any(abs(r - g) > 8 or abs(g - b) > 8 for r, g, b, a in img.getdata() if a)

        self.assertFalse(colourful(app_icon.draw("waiting", 64)))
        self.assertTrue(colourful(app_icon.draw("connected", 64)))

    def test_error_marks_the_corner_red(self):
        r, g, b, _ = app_icon.draw("error", 64).getpixel((56, 56))
        self.assertGreater(r, 180)
        self.assertLess(max(g, b), 80)


if __name__ == "__main__":
    unittest.main()
