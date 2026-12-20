"""Command line entry point. Run `python -m flaky --help` for usage."""

import argparse
from pathlib import Path

from flaky.detector import find_flaky
from flaky.parser import TestResult, load_reports


def main() -> None:
    parser = argparse.ArgumentParser(prog="flaky", description="Find flaky tests.")
    parser.add_argument(
        "folder", type=Path, nargs="?", help="contains <commit>/<run>.xml files"
    )
    parser.add_argument("--save", action="store_true", help="save the folder's results to the database")
    parser.add_argument("--db", action="store_true", help="check the results saved in the database")
    args = parser.parse_args()
    if args.db == bool(args.folder):
        parser.error("give either a reports folder or --db")
    if args.db and args.save:
        parser.error("--save needs a reports folder")

    results = load_reports(args.folder) if args.folder else []
    if args.folder and not results:
        parser.error(f"no test results found in {args.folder}/<commit>/*.xml")
    if args.save or args.db:
        results = use_database(parser, results)

    flaky = find_flaky(results)
    print(f"Read {len(results)} results, found {len(flaky)} flaky test(s).")
    for f in flaky:
        print(
            f"  {f.test}: failed {f.failures} of {f.runs} runs "
            f"({f.failure_rate:.0%}) across {f.flaky_commits} flaky commit(s)"
        )


def use_database(
    parser: argparse.ArgumentParser, results: list[TestResult]
) -> list[TestResult]:
    """Save the given results, or load all saved ones if none are given."""
    try:
        # Imported here so checking a folder works without psycopg installed.
        import psycopg

        from flaky import store
    except ImportError:
        parser.error("database support needs: pip install -r requirements.txt")
    try:
        with store.connect() as conn:
            if not results:
                return store.load_results(conn)
            store.save_results(conn, results)
            print("Saved to the database.")
            return results
    except psycopg.Error as e:
        parser.error(f"database problem: {e}")


if __name__ == "__main__":
    main()
