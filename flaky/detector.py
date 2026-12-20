"""Decide which tests are flaky."""

from collections import Counter, defaultdict
from dataclasses import dataclass

from flaky.parser import TestResult


@dataclass(frozen=True)
class FlakyTest:
    test: str
    flaky_commits: int    # commits where the test both passed and failed
    checked_commits: int  # commits where it ran at least twice
    failures: int         # failures on the flaky commits
    runs: int             # passes + failures on the flaky commits

    @property
    def failure_rate(self) -> float:
        return self.failures / self.runs


def find_flaky(results: list[TestResult]) -> list[FlakyTest]:
    """Find tests that passed AND failed on the same commit.

    Same commit means same code, so the code can't explain the difference.
    A test that fails every time on a commit is a real bug, not a flake.
    """
    # counts[test][commit] -> Counter({"passed": 2, "failed": 1})
    counts = defaultdict(lambda: defaultdict(Counter))
    for r in results:
        counts[r.test][r.commit][r.status] += 1

    flaky = []
    for test, commits in counts.items():
        mixed = [c for c in commits.values() if c["passed"] and c["failed"]]
        if mixed:
            # One run can't disagree with itself, so it tells us nothing.
            checked = sum(c["passed"] + c["failed"] >= 2 for c in commits.values())
            failures = sum(c["failed"] for c in mixed)
            runs = failures + sum(c["passed"] for c in mixed)
            flaky.append(FlakyTest(test, len(mixed), checked, failures, runs))

    # Worst first; the name breaks ties so the order is always the same.
    return sorted(flaky, key=lambda f: (-f.flaky_commits, -f.failure_rate, f.test))
