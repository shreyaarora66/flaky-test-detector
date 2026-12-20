# Flaky Test Detector

Finds tests that pass and fail at random on the same code.

A test is flaky if it both passed and failed on the **same commit**. If it
fails every time on a commit, that's a real bug and it isn't reported.

## Usage

Needs Python 3.10+. Finding flaky tests from files needs no other packages.

    python -m flaky sample_data       # find flaky tests
    python -m unittest                # run this project's own tests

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

The database tests roll back their changes. They are skipped if Postgres
isn't running.

## Roadmap

- [x] Parse JUnit XML and detect flaky tests
- [x] Store results in Postgres
- [x] Flakiness scores in SQL
- [ ] API and GitHub Action
- [ ] Pull request comments
- [ ] Dashboard
- [ ] Rerun tests to find the root cause
