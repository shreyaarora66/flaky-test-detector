"""DEMO ONLY, never merge: shows the pull request comment with real failures."""

import os
import unittest


class DemoTests(unittest.TestCase):
    def test_sometimes_fails(self):
        # Simulates a flaky test: fails on the first try, passes on a re-run of the same code.
        self.assertNotEqual(os.environ.get("GITHUB_RUN_ATTEMPT"), "1", "demo: timed out")

    def test_real_bug(self):
        self.assertEqual(100 - 10, 100, "demo: discount not applied")
