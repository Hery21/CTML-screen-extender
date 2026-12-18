"""Offline tests: no device, no admin, no virtual display needed.

Run from the repo root:  python -m unittest
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "vendor", "hashi", "python")]
