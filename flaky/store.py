"""Save test results to Postgres and read them back."""

import os
from collections import defaultdict

import psycopg

from flaky.parser import TestResult

DEFAULT_URL = "postgresql://postgres@localhost:5432/flaky"


def connect() -> psycopg.Connection:
    """Connect to $DATABASE_URL, or to the local database if it isn't set."""
    return psycopg.connect(os.environ.get("DATABASE_URL", DEFAULT_URL), connect_timeout=5)


def save_results(conn: psycopg.Connection, results: list[TestResult]) -> None:
    """Save results, replacing any run that was already saved."""
    by_run = defaultdict(list)
    for r in results:
        by_run[r.commit, r.run].append(r)

    # A transaction saves everything or nothing, so a crash halfway
    # through can't leave a half-saved run behind.
    with conn.transaction(), conn.cursor() as cur:
        for (commit, run), items in by_run.items():
            # Plain DO NOTHING wouldn't return the id of an existing run.
            cur.execute(
                """
                INSERT INTO runs (commit, name) VALUES (%s, %s)
                ON CONFLICT (commit, name) DO UPDATE SET name = EXCLUDED.name
                RETURNING id
                """,
                (commit, run),
            )
            run_id = cur.fetchone()[0]
            cur.execute("DELETE FROM test_results WHERE run_id = %s", (run_id,))
            # %s keeps values separate from the SQL, preventing SQL injection.
            cur.executemany(
                "INSERT INTO test_results (run_id, test, status) VALUES (%s, %s, %s)",
                [(run_id, r.test, r.status) for r in items],
            )


def load_results(conn: psycopg.Connection) -> list[TestResult]:
    rows = conn.execute(
        """
        SELECT runs.commit, runs.name, test_results.test, test_results.status
        FROM test_results
        JOIN runs ON runs.id = test_results.run_id
        ORDER BY test_results.id
        """
    )
    return [TestResult(*row) for row in rows]
