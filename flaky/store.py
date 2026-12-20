"""Save test results to Postgres and read them back."""

import os
from collections import defaultdict
from dataclasses import asdict
from pathlib import Path

import psycopg

from flaky.detector import FlakyTest
from flaky.parser import TestResult

SCHEMA = Path(__file__).parent.parent / "schema.sql"
DEFAULT_URL = "postgresql://postgres@localhost:5432/flaky"


def connect() -> psycopg.Connection:
    """Connect to $DATABASE_URL, or to the local database if it isn't set."""
    return psycopg.connect(os.environ.get("DATABASE_URL", DEFAULT_URL), connect_timeout=5)


def create_tables(conn: psycopg.Connection) -> None:
    """Create any missing tables. Existing tables and data are left alone."""
    conn.execute(SCHEMA.read_text(encoding="utf-8"))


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


def count_results(conn: psycopg.Connection) -> int:
    return conn.execute("SELECT count(*) FROM test_results").fetchone()[0]


def find_flaky(
    conn: psycopg.Connection, exclude_commit: str | None = None
) -> list[FlakyTest]:
    """Same answer as detector.find_flaky, but calculated by Postgres.

    Only the flaky tests are sent back, not every saved result.
    """
    rows = conn.execute(
        """
        -- Step 1: count passes and failures for each test on each commit.
        WITH per_commit AS (
            SELECT
                test_results.test,
                runs.commit,
                count(*) FILTER (WHERE status = 'passed') AS passes,
                count(*) FILTER (WHERE status = 'failed') AS failures
            FROM test_results
            JOIN runs ON runs.id = test_results.run_id
            -- Unlike <>, this keeps every row when exclude_commit is NULL.
            WHERE runs.commit IS DISTINCT FROM %s::text
            GROUP BY test_results.test, runs.commit
        ),
        -- Step 2: a commit is flaky for a test if it has both.
        labelled AS (
            SELECT *, passes > 0 AND failures > 0 AS is_flaky
            FROM per_commit
        ),
        -- Step 3: combine the commits into one row per test.
        per_test AS (
            SELECT
                test,
                count(*) FILTER (WHERE is_flaky) AS flaky_commits,
                count(*) FILTER (WHERE passes + failures >= 2) AS checked_commits,
                sum(failures) FILTER (WHERE is_flaky)::bigint AS failures,
                sum(passes + failures) FILTER (WHERE is_flaky)::bigint AS runs
            FROM labelled
            GROUP BY test
            HAVING bool_or(is_flaky)
        )
        SELECT test, flaky_commits, checked_commits, failures, runs
        FROM per_test
        ORDER BY flaky_commits DESC, failures::float8 / runs DESC, test COLLATE "C"
        """,
        (exclude_commit,),
    )
    return [FlakyTest(*row) for row in rows]


def get_summary(
    conn: psycopg.Connection, max_tests: int = 50, max_recent: int = 30
) -> dict:
    """Everything the dashboard shows: totals and the worst flaky tests."""
    runs, commits, tests = conn.execute(
        """
        SELECT
            (SELECT count(*) FROM runs),
            (SELECT count(DISTINCT commit) FROM runs),
            (SELECT count(DISTINCT test) FROM test_results)
        """
    ).fetchone()
    flaky = find_flaky(conn)
    shown = flaky[:max_tests]

    # One query for all the tests, rather than one query per test.
    rows = conn.execute(
        """
        SELECT test, commit, status
        FROM (
            SELECT
                test_results.id, test, commit, status,
                row_number() OVER (PARTITION BY test ORDER BY test_results.id DESC) AS age
            FROM test_results
            JOIN runs ON runs.id = test_results.run_id
            WHERE test = ANY(%s) AND status <> 'skipped'
        ) AS numbered
        WHERE age <= %s
        ORDER BY id
        """,
        ([f.test for f in shown], max_recent),
    )
    recent = defaultdict(list)
    for test, commit, status in rows:
        recent[test].append({"commit": commit, "status": status})

    return {
        "runs": runs,
        "commits": commits,
        "tests": tests,
        "flaky_tests": len(flaky),
        "flaky": [asdict(f) | {"recent": recent[f.test]} for f in shown],
    }
