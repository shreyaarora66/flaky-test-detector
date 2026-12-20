import os
import unittest
from unittest import mock

from tests.database import DatabaseTestCase

try:
    import psycopg
    from fastapi.testclient import TestClient

    from flaky import api
except ImportError:
    api = None

KEY = "test-key"
GOOD = {"Authorization": f"Bearer {KEY}"}
PASS = '<testsuite><testcase classname="m" name="t"/></testsuite>'
FAIL = '<testsuite><testcase classname="m" name="t"><failure/></testcase></testsuite>'


@unittest.skipIf(api is None, "API packages aren't installed")
class ApiWithoutDatabaseTests(unittest.TestCase):
    """Requests that must be rejected before anything is saved."""

    def setUp(self):
        patch = mock.patch.dict(os.environ, FLAKY_API_KEY=KEY)
        patch.start()
        self.addCleanup(patch.stop)
        self.conn = mock.Mock()
        api.app.dependency_overrides[api.get_conn] = lambda: self.conn
        self.addCleanup(api.app.dependency_overrides.clear)
        self.client = TestClient(api.app)

    def put(self, body, path="/api/reports/abc/run1"):
        response = self.client.put(path, content=body, headers=GOOD)
        self.assertEqual(self.conn.mock_calls, [])
        return response.status_code

    def test_key_is_required(self):
        for headers in ({}, {"Authorization": "Bearer wrong"}, {"Authorization": KEY}):
            with self.subTest(headers=headers):
                put = self.client.put("/api/reports/a/b", content=PASS, headers=headers)
                get = self.client.get("/api/flaky", headers=headers)
                self.assertEqual((put.status_code, get.status_code), (401, 401))

    def test_server_refuses_to_start_without_a_key(self):
        with mock.patch.dict(os.environ, FLAKY_API_KEY=""):
            with self.assertRaises(RuntimeError), TestClient(api.app):
                pass

    def test_bad_reports_are_rejected(self):
        bomb = '<!DOCTYPE x [<!ENTITY a0 "aaaaaaaaaa">'
        for i in range(1, 10):
            bomb += f'<!ENTITY a{i} "{f"&a{i - 1};" * 10}">'
        bomb += "]><x>&a9;</x>"
        cases = {
            "empty": "",
            "not xml": "hello",
            "no tests": "<testsuite/>",
            "unknown encoding": '<?xml version="1.0" encoding="nope"?><x/>',
            "expands to gigabytes": bomb,
        }
        for name, body in cases.items():
            with self.subTest(name):
                self.assertEqual(self.put(body), 400)

    def test_too_big(self):
        with mock.patch.object(api, "MAX_REPORT_BYTES", 10):
            self.assertEqual(self.put(PASS), 413)

    def test_strange_names_are_rejected(self):
        for name in ("a%00b", "a%20b", "x" * 101, "a%0A"):
            with self.subTest(name):
                self.assertEqual(self.put(PASS, f"/api/reports/{name}/run1"), 422)

    def test_database_down_gives_503_without_details(self):
        def broken():
            raise psycopg.OperationalError("secret-host refused")

        api.app.dependency_overrides[api.get_conn] = broken
        with self.assertLogs("flaky.api", "ERROR"):
            response = self.client.get("/api/flaky", headers=GOOD)
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("secret-host", response.text)


@unittest.skipIf(api is None, "API packages aren't installed")
class ApiTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        patch = mock.patch.dict(os.environ, FLAKY_API_KEY=KEY)
        patch.start()
        self.addCleanup(patch.stop)
        api.app.dependency_overrides[api.get_conn] = lambda: self.conn
        self.addCleanup(api.app.dependency_overrides.clear)
        self.client = TestClient(api.app, headers=GOOD)

    def test_upload_then_list(self):
        for run, body in (("run1", PASS), ("run2", FAIL), ("run2", FAIL)):
            response = self.client.put(f"/api/reports/abc/{run}", content=body)
            self.assertEqual((response.status_code, response.json()["saved"]), (200, 1))
        self.assertEqual(
            self.client.get("/api/flaky").json(),
            [
                {
                    "test": "m::t",
                    "flaky_commits": 1,
                    "checked_commits": 1,
                    "failures": 1,
                    "runs": 2,
                    "failure_rate": 0.5,
                }
            ],
        )

    def test_comment_uses_history_from_other_commits_only(self):
        def put(commit, run, body):
            return self.client.put(f"/api/reports/{commit}/{run}", content=body).json()["comment"]

        self.assertIsNone(put("mine", "run1", PASS))
        # It has now passed and failed here, but this commit may be the cause.
        self.assertIn("no history", put("mine", "run2", FAIL))
        put("other", "run1", PASS)
        put("other", "run2", FAIL)
        self.assertIn("flaky on 1 of 1 other commits", put("mine", "run2", FAIL))


if __name__ == "__main__":
    unittest.main()
