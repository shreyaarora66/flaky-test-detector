import unittest
from pathlib import Path

from flaky.parser import TestResult

try:
    import psycopg

    from flaky import store
except ImportError:
    psycopg = None

SCHEMA = Path(__file__).parent.parent / "schema.sql"


@unittest.skipIf(psycopg is None, "psycopg isn't installed")
class StoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # One shared connection: a failed attempt takes seconds on Windows.
        try:
            cls.conn = store.connect()
        except psycopg.OperationalError as e:
            raise unittest.SkipTest(f"no database: {e}")
        cls.addClassCleanup(cls.conn.close)

    def setUp(self):
        self.addCleanup(self.conn.rollback)
        # Work in a separate schema that is rolled back, so real data is safe.
        self.conn.execute("CREATE SCHEMA flaky_tests")
        self.conn.execute("SET LOCAL search_path TO flaky_tests")
        self.conn.execute(SCHEMA.read_text(encoding="utf-8"))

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


if __name__ == "__main__":
    unittest.main()
