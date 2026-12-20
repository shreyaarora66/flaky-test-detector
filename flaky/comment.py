"""Write the pull request comment that explains failed tests."""

from flaky.detector import FlakyTest
from flaky.parser import TestResult

MAX_LISTED = 20  # per section, to keep the comment readable


def failed_tests(results: list[TestResult]) -> list[str]:
    """Tests that failed in this run and didn't pass on a retry."""
    passed = {r.test for r in results if r.status == "passed"}
    return sorted({r.test for r in results if r.status == "failed"} - passed)


def build_comment(failed: list[str], history: list[FlakyTest]) -> str | None:
    """Return Markdown, or None if nothing failed.

    history must leave out the commit being tested. Otherwise a pull request
    that makes a test flaky could be told that it isn't to blame.
    """
    if not failed:
        return None
    flaky = {f.test: f for f in history}
    known = [flaky[t] for t in failed if t in flaky]
    new = [t for t in failed if t not in flaky]

    lines = ["### Flaky test report"]
    if new:
        lines += ["", "**Check these first: no history of being flaky**", ""]
        lines += _limited([f"- {_code(t)}" for t in new])
    if known:
        lines += ["", "**Probably not caused by this change: already flaky**", ""]
        lines += _limited(
            [
                f"- {_code(f.test)}: flaky on {f.flaky_commits} of {f.checked_commits} "
                f"other commits, failing {f.failure_rate:.0%} of runs there"
                for f in known
            ]
        )
    return "\n".join(lines)


def _limited(lines: list[str]) -> list[str]:
    extra = len(lines) - MAX_LISTED
    return lines[:MAX_LISTED] + ([f"- ...and {extra} more"] if extra > 0 else [])


def _code(name: str) -> str:
    # Test names come from the pull request, so don't let them break out of
    # the code formatting and add links or @mentions of their own.
    name = " ".join(name.replace("`", "'").split())
    return f"`{name[:200]}`"
