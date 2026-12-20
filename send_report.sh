#!/usr/bin/env bash
# Upload one report, then comment on the pull request if there is one. Problems are shown as warnings and the exit code is always
# 0, because a broken detector must not break anyone's build.

warn() {
  echo "::warning title=Flaky Test Detector::$1"
  exit 0
}

# Secrets are empty on pull requests from forks, so this is normal there.
if [ -z "$FLAKY_URL" ] || [ -z "$FLAKY_KEY" ]; then
  echo "::notice title=Flaky Test Detector::No url or key, so the report was not sent."
  exit 0
fi
[ -f "$FLAKY_REPORT" ] || warn "Report not found: $FLAKY_REPORT"
case "$FLAKY_URL" in
  https://* | http://localhost:* | http://127.0.0.1:*) ;;
  *) warn "The url must start with https:// to keep the key safe." ;;
esac

# The run id and attempt make each run unique, including re-runs.
run="$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT-$GITHUB_JOB"

# A sleeping free server takes about a minute to wake, so wait and retry.
# The key is sent through stdin so it doesn't show up in the process list.
answer=$(
  printf 'Authorization: Bearer %s\n' "$FLAKY_KEY" |
    curl --silent --show-error --header @- --upload-file "$FLAKY_REPORT" \
      --max-time 90 --retry 8 --retry-all-errors --retry-max-time "${FLAKY_RETRY_SECONDS:-180}" \
      --write-out '\n%{http_code}' \
      "${FLAKY_URL%/}/api/reports/$GITHUB_SHA/$run"
) || warn "Could not reach the server."

code=${answer##*$'\n'}
[ "$code" = 200 ] || warn "The server answered $code, so the report was not saved."
answer=${answer%$'\n'*}
echo "Report sent: $(jq -r .saved <<<"$answer") results saved."

# --- Pull request comment ---
[ -n "$PR_NUMBER" ] && [ -n "$GH_TOKEN" ] || exit 0

# A hidden marker finds our earlier comment, so it's updated, not repeated.
marker="<!-- flaky-test-detector:$GITHUB_JOB -->"
comments="repos/$GITHUB_REPOSITORY/issues/$PR_NUMBER/comments"
old=$(
  MARKER=$marker gh api --paginate "$comments" --jq \
    '.[] | select(.user.type == "Bot" and (.body | startswith(env.MARKER))) | .id'
) || warn "Could not read the pull request comments."
old=${old%%$'\n'*}

text=$(jq -r '.comment // empty' <<<"$answer")
if [ -z "$text" ]; then
  [ -n "$old" ] || exit 0  # nothing failed, now or before
  text="### Flaky test report"$'\n\n'"No failed tests in the latest run."
fi

body="$marker"$'\n'"$text"
if [ -n "$old" ]; then
  gh api --silent -X PATCH "repos/$GITHUB_REPOSITORY/issues/comments/$old" -f body="$body"
else
  gh api --silent "$comments" -f body="$body"
fi || warn 'Could not comment. The job needs the "pull-requests: write" permission.'
echo "Pull request comment is up to date."
