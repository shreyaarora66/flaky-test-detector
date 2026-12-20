# Flaky Test Detector

[![Tests](https://github.com/shreyaarora66/flaky-test-detector/actions/workflows/tests.yml/badge.svg)](https://github.com/shreyaarora66/flaky-test-detector/actions/workflows/tests.yml)

Finds tests that pass and fail at random on the same code.

A test is flaky if it both passed and failed on the **same commit**. If it
fails every time on a commit, that's a real bug and it isn't reported.

## Usage

Needs Python 3.11+. Finding flaky tests from files needs no other packages.

    python -m flaky sample_data       # find flaky tests

Reports are JUnit XML files stored as `<folder>/<commit>/<run>.xml`.

## Database

Set up once, with Postgres running on `localhost:5432` or `DATABASE_URL` set:

    python -m venv .venv
    .venv\Scripts\activate
    python -m pip install -r requirements.txt

`db.cmd` controls a portable Postgres in `%USERPROFILE%\postgres-portable`:

    .\db start       # also: stop, status
    .\db setup       # create the database and tables
    .\db shell       # run SQL yourself

Then save results and check everything saved so far:

    python -m flaky sample_data --save
    python -m flaky --db

Saving the same run again replaces it instead of counting it twice.

## API

Choose a secret key and start the server (PowerShell):

    $env:FLAKY_API_KEY = python -c "import secrets; print(secrets.token_urlsafe(32))"
    python -m uvicorn flaky.api:app

| Request | What it does |
|---|---|
| `PUT /api/reports/<commit>/<run>` | Save one report; the body is the XML file |
| `GET /api/flaky` | List flaky tests, worst first |
| `GET /health` | Check the server is up (no key needed) |

Send the key as `Authorization: Bearer <key>`. Interactive docs are at
<http://localhost:8000/docs>.

## GitHub Action

Add this after the tests in any workflow that writes a JUnit XML report:

    - uses: shreyaarora66/flaky-test-detector@main
      if: ${{ !cancelled() }}   # failed runs matter most
      with:
        url: ${{ vars.FLAKY_URL }}
        key: ${{ secrets.FLAKY_API_KEY }}
        report: report.xml

To get pull request comments, also give the job this permission:

    permissions:
      contents: read
      pull-requests: write

The comment separates failures that were already flaky on other commits from
new ones to check first. It's a hint based on history, not proof. Pull requests
from forks get no comment, because GitHub doesn't share secrets with them.

With pytest, `pytest --junitxml=report.xml` writes the report.

- It never fails your build. Problems appear as warnings.
- A test needs at least two runs on the same commit to be checked, so run the
  workflow nightly as well, or re-run failed jobs.
- If you test on several systems or Python versions, send reports from only
  one of them. Otherwise a test that fails on just one would look flaky.

## Dashboard

Set `FLAKY_PUBLIC` to `true` to show a read-only dashboard at `/`. Anyone with
the address can see test names and failure rates, so it's off by default.

## Hosting

[render.yaml](render.yaml) runs the API on Render's free plan, with the
database on Neon. In Render, create a Blueprint from this repo and paste the
Neon connection string when asked for `DATABASE_URL`. Render generates
`FLAKY_API_KEY`; copy it from the service's Environment page.

Free servers sleep after 15 idle minutes and take about a minute to wake, so
clients should retry.

## Tests

    python -m unittest

The database tests roll back their changes. They are skipped if Postgres
isn't running.

## Roadmap

- [x] Parse JUnit XML and detect flaky tests
- [x] Store results in Postgres
- [x] Flakiness scores in SQL
- [x] API to receive reports
- [x] GitHub Action to send reports
- [x] Pull request comments
- [x] Dashboard
- [ ] Rerun tests to find the root cause
