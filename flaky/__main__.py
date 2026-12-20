"""Command line entry point: python -m flaky <reports folder>"""

import argparse
from pathlib import Path

from flaky.detector import find_flaky
from flaky.parser import load_reports


def main() -> None:
    parser = argparse.ArgumentParser(prog="flaky", description="Find flaky tests.")
    parser.add_argument("folder", type=Path, help="contains <commit>/<run>.xml files")
    folder = parser.parse_args().folder

    results = load_reports(folder)
    if not results:
        parser.error(f"no test results found in {folder}/<commit>/*.xml")

    flaky = find_flaky(results)
    print(f"Read {len(results)} results, found {len(flaky)} flaky test(s).")
    for f in flaky:
        print(
            f"  {f.test}: failed {f.failures} of {f.runs} runs "
            f"({f.failure_rate:.0%}) across {f.flaky_commits} flaky commit(s)"
        )


if __name__ == "__main__":
    main()
