"""Web API that receives test reports, and a dashboard that shows flaky tests.

Every /api request must send the header:  Authorization: Bearer <FLAKY_API_KEY>
The dashboard needs no key, so it's off unless FLAKY_PUBLIC is "true".
"""

import hmac
import io
import logging
import os
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path as FilePath
from typing import Annotated

import psycopg
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Path, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles

from flaky import store
from flaky.comment import build_comment, failed_tests
from flaky.parser import parse_report

MAX_REPORT_BYTES = 10 * 1024 * 1024
SUMMARY_SECONDS = 60
STATIC = FilePath(__file__).parent / "static"

log = logging.getLogger(__name__)


def get_api_key() -> str:
    key = os.environ.get("FLAKY_API_KEY", "")
    if not key:
        raise RuntimeError("Set the FLAKY_API_KEY environment variable first.")
    return key


@asynccontextmanager
async def lifespan(app: FastAPI):
    get_api_key()  # refuse to start without a key, rather than run unprotected
    yield


def require_key(
    sent: Annotated[
        HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))
    ],
) -> None:
    # compare_digest takes the same time however many characters match, so
    # response times can't be used to guess the key piece by piece.
    if sent is None or not hmac.compare_digest(
        sent.credentials.encode(), get_api_key().encode()
    ):
        raise HTTPException(401, "Missing or wrong API key", {"WWW-Authenticate": "Bearer"})


def get_conn():
    with store.connect() as conn:
        yield conn


async def read_report(request: Request) -> bytes:
    """Read the body in chunks, stopping early if it's too big."""
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_REPORT_BYTES:
            raise HTTPException(413, "Report is larger than 10 MB")
    return bytes(body)


app = FastAPI(title="Flaky Test Detector", lifespan=lifespan)
# The key is checked before anything else, including reading the upload.
api = APIRouter(prefix="/api", dependencies=[Depends(require_key)])

Conn = Annotated[psycopg.Connection, Depends(get_conn)]
Name = Annotated[str, Path(pattern=r"^[A-Za-z0-9._-]{1,100}$")]


@app.get("/health")
def health():
    return {"status": "ok"}


@api.put("/reports/{commit}/{run}")
def upload_report(
    commit: Name, run: Name, body: Annotated[bytes, Depends(read_report)], conn: Conn
):
    """Save one JUnit XML report. Sending it again replaces the first copy.

    The answer's "comment" explains any failed tests, ready for a pull request.
    """
    try:
        results = parse_report(io.BytesIO(body), commit, run)
    except (SyntaxError, LookupError, ValueError):  # bad XML or bad encoding
        raise HTTPException(400, "Body is not valid XML")
    if not results:
        raise HTTPException(400, "No <testcase> found in the report")
    # save_results commits before returning, so "saved" is always true.
    store.save_results(conn, results)
    failed = failed_tests(results)
    history = store.find_flaky(conn, exclude_commit=commit) if failed else []
    return {"saved": len(results), "comment": build_comment(failed, history)}


@api.get("/flaky")
def list_flaky(conn: Conn):
    return [
        {
            "test": f.test,
            "flaky_commits": f.flaky_commits,
            "checked_commits": f.checked_commits,
            "failures": f.failures,
            "runs": f.runs,
            "failure_rate": round(f.failure_rate, 4),
        }
        for f in store.find_flaky(conn)
    ]


class SummaryCache:
    """Keeps the dashboard's data for a minute.

    Anyone can open the dashboard, so without this, a burst of visitors would
    mean a burst of database queries.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._summary = None
        self._expires = 0.0

    def get(self) -> dict:
        # The lock makes simultaneous visitors share one query.
        with self._lock:
            if time.monotonic() >= self._expires:
                with store.connect() as conn:
                    self._summary = store.get_summary(conn)
                self._expires = time.monotonic() + SUMMARY_SECONDS
            return self._summary


summary_cache = SummaryCache()


def require_public() -> None:
    if os.environ.get("FLAKY_PUBLIC", "").lower() != "true":
        raise HTTPException(404, "The public dashboard is turned off")


@app.get("/", dependencies=[Depends(require_public)], include_in_schema=False)
def dashboard():
    # Only our own files may load, a second defence against injected scripts.
    policy = "default-src 'self'; img-src data:; frame-ancestors 'none'; base-uri 'none'"
    return FileResponse(STATIC / "index.html", headers={"Content-Security-Policy": policy})


@app.get("/summary", dependencies=[Depends(require_public)])
def summary():
    return summary_cache.get()


@app.exception_handler(psycopg.OperationalError)
def database_down(request: Request, error: psycopg.OperationalError):
    # Details go in the log: they can include host names, so not to the caller.
    log.error("Database unavailable: %s", error)
    return JSONResponse({"detail": "Database unavailable"}, status_code=503)


app.include_router(api)
app.mount("/static", StaticFiles(directory=STATIC))
