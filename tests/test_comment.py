import unittest

from flaky.comment import build_comment, failed_tests
from flaky.detector import FlakyTest
from flaky.parser import TestResult


class CommentTests(unittest.TestCase):
    def test_retried_tests_that_passed_did_not_fail(self):
        data = [("retried", "failed"), ("retried", "passed"), ("bad", "failed"), ("ok", "passed")]
        results = [TestResult("a", "run1", test, status) for test, status in data]
        self.assertEqual(failed_tests(results), ["bad"])

    def test_no_failures_means_no_comment(self):
        self.assertIsNone(build_comment([], []))

    def test_known_flaky_and_new_failures_are_separated(self):
        text = build_comment(["new", "old"], [FlakyTest("old", 2, 3, 2, 8)])
        new, known = text.split("**Probably not caused by this change")
        self.assertIn("- `new`", new)
        self.assertIn("- `old`: flaky on 2 of 3 other commits, failing 25% of runs", known)

    def test_names_cannot_break_out_of_code_formatting(self):
        text = build_comment(["x` @someone\n# Title"], [])
        self.assertIn("- `x' @someone # Title`", text)

    def test_long_lists_are_shortened(self):
        text = build_comment([f"t{i}" for i in range(25)], [])
        self.assertEqual(text.count("- `"), 20)
        self.assertIn("...and 5 more", text)


if __name__ == "__main__":
    unittest.main()
