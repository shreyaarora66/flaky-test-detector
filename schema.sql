-- One row per CI run (one report file).
CREATE TABLE IF NOT EXISTS runs (
    id     bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    commit text NOT NULL,
    name   text NOT NULL,
    -- Loading the same report twice must not create a second run.
    UNIQUE (commit, name)
);

-- One row per test in a run. A test can appear more than once in the same
-- run, because some tools retry failures and report every attempt.
CREATE TABLE IF NOT EXISTS test_results (
    id     bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id bigint NOT NULL REFERENCES runs (id) ON DELETE CASCADE,
    test   text NOT NULL,
    status text NOT NULL CHECK (status IN ('passed', 'failed', 'skipped'))
);

-- Postgres doesn't index foreign keys by itself.
CREATE INDEX IF NOT EXISTS test_results_run_id_idx ON test_results (run_id);
