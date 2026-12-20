import random
import unittest

from flaky.detector import find_flaky
from flaky.parser import TestResult
from tests.database import DatabaseTestCase

try:
    import psycopg

    from flaky import store
except ImportError:
    psycopg = None


class StoreTests(DatabaseTestCase):
    def test_creating_tables_again_keeps_the_data(self):
        data = [TestResult("a", "run1", "t", "passed")]
        store.save_results(self.conn, data)
        store.create_tables(self.conn)
        self.assertEqual(store.load_results(self.conn), data)

    def test_results_survive_a_round_trip(self):
        data = [
            TestResult("a", "run1", "t1", "passed"),
            TestResult("a", "run1", "t2", "skipped"),
            TestResult("a", "run2", "t1", "failed"),
        ]
        store.save_results(self.conn, data)
        self.assertEqual(store.load_results(self.conn), data)

    def test_saving_a_run_again_replaces_it(self):
        other = TestResult("a", "run2", "t", "passed")
        store.save_results(self.conn, [TestResult("a", "run1", "t", "failed"), other])
        new = TestResult("a", "run1", "t", "passed")
        store.save_results(self.conn, [new])
        self.assertEqual(store.load_results(self.conn), [other, new])

    def test_retries_in_one_run_are_all_kept(self):
        data = [
            TestResult("a", "run1", "t", "failed"),
            TestResult("a", "run1", "t", "passed"),
        ]
        store.save_results(self.conn, data)
        self.assertEqual(store.load_results(self.conn), data)

    def test_bad_status_saves_nothing(self):
        data = [
            TestResult("a", "run1", "t", "passed"),
            TestResult("a", "run2", "t", "exploded"),
        ]
        with self.assertRaises(psycopg.errors.CheckViolation):
            store.save_results(self.conn, data)
        self.assertEqual(store.load_results(self.conn), [])

    def test_sql_and_python_find_the_same_flaky_tests(self):
        # Random data covers combinations nobody would think to write down.
        rng = random.Random(1)  # fixed seed, so this test isn't flaky itself!
        statuses = ["passed", "passed", "passed", "failed", "skipped"]
        data = [
            TestResult(f"c{commit}", f"run{run}", f"{prefix}{n}", rng.choice(statuses))
            for commit in range(8)
            for run in range(rng.randint(1, 4))
            for prefix in ("t", "T", "_é")
            for n in range(10)
        ]
        store.save_results(self.conn, data)
        expected = find_flaky(data)
        self.assertGreater(len(expected), 5)
        self.assertEqual(store.find_flaky(self.conn), expected)
        self.assertEqual(store.count_results(self.conn), len(data))
        self.assertEqual(
            store.find_flaky(self.conn, exclude_commit="c3"),
            find_flaky([r for r in data if r.commit != "c3"]),
        )

    def test_summary_limits_tests_and_recent_runs(self):
        data = [
            TestResult("a", f"run{i}", test, status)
            for i, status in enumerate(["failed", "passed", "skipped", "passed", "failed"])
            for test in ("t1", "t2")
        ]
        store.save_results(self.conn, data)
        summary = store.get_summary(self.conn, max_tests=1, max_recent=3)
        self.assertEqual(summary["flaky_tests"], 2)
        [shown] = summary["flaky"]
        self.assertEqual(shown["test"], "t1")
        self.assertEqual([r["status"] for r in shown["recent"]], ["passed", "passed", "failed"])

    def test_empty_database_has_no_flaky_tests(self):
        self.assertEqual(store.find_flaky(self.conn), [])
        self.assertEqual(store.get_summary(self.conn)["runs"], 0)


if __name__ == "__main__":
    unittest.main()
