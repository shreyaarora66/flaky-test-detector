import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

SCRIPT = Path(__file__).parent.parent / "send_report.sh"
MARKER = "<!-- flaky-test-detector:test -->"

# Stands in for the GitHub CLI: lists $FAKE_COMMENTS and logs everything else.
FAKE_GH = """#!/usr/bin/env bash
if [ "$2" = --paginate ]; then jq -r "$5" <<<"$FAKE_COMMENTS"; exit; fi
printf '%s\\n' "$@" >> "$FAKE_LOG"
exit "${FAKE_EXIT:-0}"
"""


class Server(BaseHTTPRequestHandler):
    def do_PUT(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self.server.seen.append((self.path, self.headers["Authorization"]))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({"saved": 3, "comment": self.server.comment}).encode())

    def log_message(self, *args):
        pass


@unittest.skipUnless(shutil.which("bash") and shutil.which("jq"), "needs bash and jq")
class SendReportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        (self.tmp / "gh").write_text(FAKE_GH)
        (self.tmp / "gh").chmod(0o755)
        (self.tmp / "report.xml").write_text("<testsuite/>")

        self.server = HTTPServer(("127.0.0.1", 0), Server)
        self.server.seen, self.server.comment = [], None
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def send(self, comments=(), **env):
        """Run the script; return its output and what it asked gh to do."""
        log = self.tmp / "log"
        log.write_text("")
        defaults = {
            "PATH": f"{self.tmp}{os.pathsep}{os.environ['PATH']}",
            "FLAKY_URL": f"http://127.0.0.1:{self.server.server_port}",
            "FLAKY_KEY": "secret",
            "FLAKY_REPORT": str(self.tmp / "report.xml"),
            "GH_TOKEN": "token",
            "PR_NUMBER": "7",
            "GITHUB_REPOSITORY": "me/repo",
            "GITHUB_RUN_ID": "1",
            "GITHUB_RUN_ATTEMPT": "2",
            "GITHUB_JOB": "test",
            "GITHUB_SHA": "abc",
            "FAKE_COMMENTS": json.dumps(list(comments)),
            "FAKE_LOG": str(log),
        }
        done = subprocess.run(
            ["bash", str(SCRIPT)], env={**os.environ, **defaults, **env},
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout, log.read_text()

    def comment(self, id, body, type="Bot"):
        return {"id": id, "body": body, "user": {"type": type}}

    def test_report_is_sent_with_the_key(self):
        out, _ = self.send()
        self.assertEqual(self.server.seen, [("/api/reports/abc/1-2-test", "Bearer secret")])
        self.assertIn("3 results saved", out)

    def test_failures_create_a_comment(self):
        self.server.comment = "line 1\n- `$(exit 9)`"
        other = self.comment(1, "unrelated")
        person = self.comment(2, MARKER, type="User")
        _, log = self.send([other, person])
        self.assertIn("\nrepos/me/repo/issues/7/comments\n", log)
        self.assertNotIn("PATCH", log)
        self.assertIn(f"body={MARKER}\nline 1\n- `$(exit 9)`\n", log)

    def test_existing_comment_is_updated(self):
        self.server.comment = "still failing"
        _, log = self.send([self.comment(5, f"{MARKER}\nold")])
        self.assertIn("PATCH\nrepos/me/repo/issues/comments/5\n", log)
        self.assertIn("still failing", log)

    def test_old_comment_is_cleared_once_tests_pass(self):
        _, log = self.send([self.comment(5, f"{MARKER}\nold")])
        self.assertIn("No failed tests in the latest run.", log)

    def test_no_comment_when_not_needed(self):
        self.assertEqual(self.send()[1], "")  # nothing failed
        self.server.comment = "failing"
        self.assertEqual(self.send(PR_NUMBER="")[1], "")  # not a pull request
        self.assertEqual(self.send(GH_TOKEN="")[1], "")  # comments turned off

    def test_missing_permission_is_only_a_warning(self):
        self.server.comment = "failing"
        self.assertIn("::warning", self.send(FAKE_EXIT="1")[0])


if __name__ == "__main__":
    unittest.main()
