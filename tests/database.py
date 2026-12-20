"""Shared setup for tests that need Postgres."""

import unittest
from pathlib import Path

try:
    import psycopg

    from flaky import store
except ImportError:
    psycopg = None

SCHEMA = Path(__file__).parent.parent / "schema.sql"


@unittest.skipIf(psycopg is None, "psycopg isn't installed")
class DatabaseTestCase(unittest.TestCase):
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
