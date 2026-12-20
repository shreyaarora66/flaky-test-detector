import tempfile
import unittest
from pathlib import Path

from flaky.detector import find_flaky
from flaky.parser import TestResult, load_reports


def results(test, commit, *statuses):
    return [TestResult(commit, f"run{i}", test, s) for i, s in enumerate(statuses)]


class DetectorTests(unittest.TestCase):
    def test_pass_and_fail_on_same_commit_is_flaky(self):
        [found] = find_flaky(results("t", "a", "passed", "failed", "passed", "passed"))
        self.assertEqual((found.failures, found.runs), (1, 4))
        self.assertEqual(found.failure_rate, 0.25)

    def test_always_failing_is_a_real_bug(self):
        self.assertEqual(find_flaky(results("t", "a", "failed", "failed")), [])

    def test_fail_then_fixed_in_next_commit_is_not_flaky(self):
        data = results("t", "a", "failed") + results("t", "b", "passed")
        self.assertEqual(find_flaky(data), [])

    def test_skipped_runs_are_ignored(self):
        self.assertEqual(find_flaky(results("t", "a", "passed", "skipped")), [])

    def test_commits_with_one_run_are_not_counted_as_checked(self):
        data = results("t", "a", "passed", "failed")
        data += results("t", "b", "passed", "passed")
        data += results("t", "c", "passed", "skipped")
        [found] = find_flaky(data)
        self.assertEqual((found.flaky_commits, found.checked_commits), (1, 2))

    def test_worst_test_comes_first(self):
        data = results("mild", "a", "passed", "passed", "failed")
        data += results("bad", "a", "passed", "failed", "failed")
        self.assertEqual([f.test for f in find_flaky(data)], ["bad", "mild"])


class ParserTests(unittest.TestCase):
    def test_reads_every_status_and_uses_folder_as_commit(self):
        xml = """<testsuites><testsuite>
            <testcase classname="m" name="ok"/>
            <testcase classname="m" name="bad"><failure/></testcase>
            <testcase classname="m" name="crash"><error/></testcase>
            <testcase name="skip"><skipped/></testcase>
        </testsuite></testsuites>"""
        with tempfile.TemporaryDirectory() as tmp:
            commit = Path(tmp, "abc123")
            commit.mkdir()
            (commit / "run1.xml").write_text(xml, encoding="utf-8")
            found = load_reports(Path(tmp))
        self.assertEqual(
            found,
            [
                TestResult("abc123", "run1", "m::ok", "passed"),
                TestResult("abc123", "run1", "m::bad", "failed"),
                TestResult("abc123", "run1", "m::crash", "failed"),
                TestResult("abc123", "run1", "skip", "skipped"),
            ],
        )


if __name__ == "__main__":
    unittest.main()
