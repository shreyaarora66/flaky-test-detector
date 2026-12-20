# Flaky Test Detector

Finds tests that pass and fail at random on the same code.

A test is flaky if it both passed and failed on the **same commit**. If it
fails every time on a commit, that's a real bug and it isn't reported.

## Usage

Needs Python 3.10+ and no other packages.

    python -m flaky sample_data       # find flaky tests
    python -m unittest                # run this project's own tests

Reports are JUnit XML files stored as `<folder>/<commit>/<run>.xml`.

## Roadmap

- [x] Parse JUnit XML and detect flaky tests
- [ ] Store results in Postgres
- [ ] Flakiness scores in SQL
- [ ] API and GitHub Action
- [ ] Pull request comments
- [ ] Dashboard
- [ ] Rerun tests to find the root cause
