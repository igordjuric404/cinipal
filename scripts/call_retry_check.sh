#!/usr/bin/env bash
# Unlocked shell test for cinipal-logs and cinipal-metrics retry & timeout (M01-03).
# Runs a local stub HTTP server and verifies:
#   1. cinipal-logs retries HTTP 429 once, redacts tokens in error text, and succeeds.
#   2. cinipal-logs retries a per-call timeout once with its own timeout and succeeds.
#   3. cinipal-metrics retries HTTP 503 once and succeeds.
#   4. cinipal-metrics does NOT retry HTTP 400.
#   5. cinipal-logs retries a connection error and logs each attempt to stderr.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOGS_BIN="${REPO_ROOT}/agent/bin/cinipal-logs"
METRICS_BIN="${REPO_ROOT}/agent/bin/cinipal-metrics"

TMP_DIR="$(mktemp -d)"
SERVER_PID=""
cleanup() {
  if [ -n "$SERVER_PID" ]; then
    kill "$SERVER_PID" >/dev/null 2>&1 || true
    wait "$SERVER_PID" >/dev/null 2>&1 || true
  fi
  rm -rf "$TMP_DIR"
}
trap cleanup EXIT

PORT_FILE="${TMP_DIR}/port"
COUNT_FILE="${TMP_DIR}/counts.json"

python3 - "$PORT_FILE" "$COUNT_FILE" <<'PY' &
import http.server
import json
import socketserver
import sys
import threading
import time
import urllib.parse

port_file, count_file = sys.argv[1], sys.argv[2]
counts = {}
lock = threading.Lock()


def save_counts():
    with open(count_file, "w", encoding="utf-8") as f:
        json.dump(counts, f)


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)
        q = (params.get("query") or [""])[0]
        with lock:
            counts[q] = counts.get(q, 0) + 1
            n = counts[q]
            save_counts()

        if q == "loki_429_then_ok":
            if n == 1:
                self.send_response(429)
                self.end_headers()
                self.wfile.write(b"rate limited for token sk-ant-secretvalue1234567890")
                return
            payload = {
                "status": "success",
                "data": {
                    "result": [
                        {
                            "stream": {"service_name": "orders-sync"},
                            "values": [["1700000000000000000", "recovered after 429"]],
                        }
                    ]
                },
            }
            body = json.dumps(payload).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)
            return

        if q == "loki_timeout_then_ok":
            if n == 1:
                time.sleep(2.5)
                try:
                    self.send_response(200)
                    self.end_headers()
                except BrokenPipeError:
                    pass
                return
            payload = {
                "status": "success",
                "data": {
                    "result": [
                        {
                            "stream": {"service_name": "orders-sync"},
                            "values": [["1700000001000000000", "recovered after timeout"]],
                        }
                    ]
                },
            }
            body = json.dumps(payload).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)
            return

        if q == "prom_503_then_ok":
            if n == 1:
                self.send_response(503)
                self.end_headers()
                self.wfile.write(b"upstream overloaded")
                return
            payload = {
                "status": "success",
                "data": {
                    "result": [
                        {
                            "metric": {"__name__": "up", "service": "orders-sync"},
                            "values": [[1700000000, "1"]],
                        }
                    ]
                },
            }
            body = json.dumps(payload).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)
            return

        if q == "prom_400_no_retry":
            self.send_response(400)
            self.end_headers()
            self.wfile.write(b"bad promql")
            return

        self.send_response(404)
        self.end_headers()


class ThreadedServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True


srv = ThreadedServer(("127.0.0.1", 0), Handler)
with open(port_file, "w", encoding="utf-8") as f:
    f.write(str(srv.server_address[1]))
srv.serve_forever()
PY
SERVER_PID=$!

for _ in $(seq 1 50); do
  if [ -s "$PORT_FILE" ]; then
    break
  fi
  sleep 0.1
done
[ -s "$PORT_FILE" ] || { echo "FAIL: stub server did not start" >&2; exit 1; }
PORT="$(cat "$PORT_FILE")"
BASE_URL="http://127.0.0.1:${PORT}"

# 1. cinipal-logs: 429 then 200, with secret redaction in stderr
out1="${TMP_DIR}/out1"
err1="${TMP_DIR}/err1"
LOKI_URL="$BASE_URL" CALL_TIMEOUT_TOOL_S=5 CALL_RETRIES_TOOL=1 CALL_BACKOFF_TOOL_S=0 \
  "$LOGS_BIN" "loki_429_then_ok" >"$out1" 2>"$err1"
grep -q "recovered after 429" "$out1" || { echo "FAIL: expected log line after 429 retry" >&2; exit 1; }
if grep -q "sk-ant-secretvalue1234567890" "$err1"; then
  echo "FAIL: secret leaked in stderr" >&2
  exit 1
fi
grep -q '\[redacted\]' "$err1" || { echo "FAIL: expected [redacted] in stderr" >&2; exit 1; }
[ "$(grep -c '"event":"call_attempt"' "$err1")" -eq 2 ] || { echo "FAIL: expected 2 attempt events for 429" >&2; exit 1; }

# 2. cinipal-logs: timeout on attempt 1, 200 on attempt 2
out2="${TMP_DIR}/out2"
err2="${TMP_DIR}/err2"
LOKI_URL="$BASE_URL" CALL_TIMEOUT_TOOL_S=1 CALL_RETRIES_TOOL=1 CALL_BACKOFF_TOOL_S=0 \
  "$LOGS_BIN" "loki_timeout_then_ok" >"$out2" 2>"$err2"
grep -q "recovered after timeout" "$out2" || { echo "FAIL: expected log line after timeout retry" >&2; exit 1; }
[ "$(grep -c '"timeout_s":1' "$err2")" -eq 2 ] || { echo "FAIL: expected timeout_s=1 on both attempts" >&2; exit 1; }

# 3. cinipal-metrics: 503 then 200
out3="${TMP_DIR}/out3"
err3="${TMP_DIR}/err3"
PROM_URL="$BASE_URL" CALL_TIMEOUT_TOOL_S=5 CALL_RETRIES_TOOL=1 CALL_BACKOFF_TOOL_S=0 \
  "$METRICS_BIN" "prom_503_then_ok" >"$out3" 2>"$err3"
grep -q "orders-sync" "$out3" || { echo "FAIL: expected series after 503 retry" >&2; exit 1; }
[ "$(grep -c '"event":"call_attempt"' "$err3")" -eq 2 ] || { echo "FAIL: expected 2 attempt events for 503" >&2; exit 1; }

# 4. cinipal-metrics: 400 is not retried
out4="${TMP_DIR}/out4"
err4="${TMP_DIR}/err4"
if PROM_URL="$BASE_URL" CALL_TIMEOUT_TOOL_S=5 CALL_RETRIES_TOOL=2 CALL_BACKOFF_TOOL_S=0 \
  "$METRICS_BIN" "prom_400_no_retry" >"$out4" 2>"$err4"; then
  echo "FAIL: expected non-zero exit on 400" >&2
  exit 1
fi
[ "$(grep -c '"event":"call_attempt"' "$err4")" -eq 1 ] || { echo "FAIL: 400 must not be retried" >&2; exit 1; }

# 5. cinipal-logs: connection error retried once
closed_port="$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); p=s.getsockname()[1]; s.close(); print(p)')"
out5="${TMP_DIR}/out5"
err5="${TMP_DIR}/err5"
if LOKI_URL="http://127.0.0.1:${closed_port}" CALL_TIMEOUT_TOOL_S=2 CALL_RETRIES_TOOL=1 CALL_BACKOFF_TOOL_S=0 \
  "$LOGS_BIN" "loki_conn_refused" >"$out5" 2>"$err5"; then
  echo "FAIL: expected non-zero exit on connection refused" >&2
  exit 1
fi
[ "$(grep -c '"event":"call_attempt"' "$err5")" -eq 2 ] || { echo "FAIL: expected 2 attempt events on connection error" >&2; exit 1; }

echo "call_retry_check.sh: all 5 checks passed"
