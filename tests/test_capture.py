"""Captures share one D3D11 context per GPU, so no two may touch it at once."""

import threading
import time
import unittest

from windows_capture import WindowsScreenSource


class SharedContext:
    """A camera that notices another call running at the same time."""

    def __init__(self):
        self.busy = 0
        self.overlapped = False

    def use(self):
        self.busy += 1
        self.overlapped |= self.busy > 1
        time.sleep(0.005)
        self.busy -= 1

    grab = release = lambda self: self.use()


class CaptureLockTest(unittest.TestCase):
    def test_grab_and_release_never_overlap_across_sources(self):
        context = SharedContext()
        sources = []
        for _ in range(2):
            source = WindowsScreenSource.__new__(WindowsScreenSource)  # no real DXGI
            source._cam, source._bg = context, None
            sources.append(source)

        def stream(source):
            for _ in range(20):
                source._refresh_background()
            source.close()

        threads = [threading.Thread(target=stream, args=(s,)) for s in sources]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertFalse(context.overlapped)


if __name__ == "__main__":
    unittest.main()
