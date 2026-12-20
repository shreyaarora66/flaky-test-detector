"""Turn JUnit XML reports into simple Python objects."""

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO


@dataclass(frozen=True)
class TestResult:
    commit: str
    run: str
    test: str
    status: str  # "passed", "failed" or "skipped"


def parse_report(source: Path | BinaryIO, commit: str, run: str) -> list[TestResult]:
    """Read one XML report, which holds the results of one CI run."""
    results = []
    # iter() finds <testcase> at any depth, because some tools wrap
    # everything in <testsuites> and others don't.
    for case in ET.parse(source).getroot().iter("testcase"):
        classname = case.get("classname", "")
        name = case.get("name", "")
        test = f"{classname}::{name}" if classname else name
        results.append(TestResult(commit, run, test, _status(case)))
    return results


def _status(case: ET.Element) -> str:
    # JUnit has no "passed" marker: a test passed if nothing else is recorded.
    if case.find("failure") is not None or case.find("error") is not None:
        return "failed"
    if case.find("skipped") is not None:
        return "skipped"
    return "passed"


def load_reports(folder: Path) -> list[TestResult]:
    """Load every report stored as <folder>/<commit>/<run>.xml."""
    results = []
    for path in sorted(folder.glob("*/*.xml")):
        results.extend(parse_report(path, commit=path.parent.name, run=path.stem))
    return results
