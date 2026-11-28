#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/.."
proof_python="${PYTHON:-python3}"
proof_dir="$(mktemp -d)"
proof_session="proofmargin-smoke-$$"
proof_pid=

proof_browser() {
  npx --yes --package @playwright/cli@0.1.25 playwright-cli "$@"
}
cleanup() {
  proof_browser "-s=$proof_session" close >/dev/null 2>&1 || true
  if [ -n "$proof_pid" ]; then
    kill "$proof_pid" 2>/dev/null || true
    wait "$proof_pid" 2>/dev/null || true
  fi
  rm -rf "$proof_dir"
}
trap cleanup EXIT
PYTHONPATH=tests "$proof_python" - "$proof_dir" <<'PY'
from pathlib import Path
import json
import sys
from test_app import sample_pdf

root = Path(sys.argv[1])
source = Path('tests/browser_smoke.cjs').read_text(encoding='utf-8')
(root / 'browser_smoke.cjs').write_text(
    source.replace("'PROOFMARGIN_SMOKE_FIXTURES'", json.dumps(str(root))), encoding='utf-8')
(root / 'calibration-a.pdf').write_bytes(sample_pdf(table=True))
(root / 'calibration-b.pdf').write_bytes(sample_pdf('Error declined from 10 to 7.'))
(root / 'calibration.tex').write_text(
    r'\section{Calibration}' + '\n' + r'\begin{equation} x=1 \label{eq:calibration} \end{equation}', encoding='utf-8')
PY
PROOFMARGIN_DATA="$proof_dir/data" PORT=0 "$proof_python" app.py >"$proof_dir/server.log" 2>&1 &
proof_pid=$!
proof_url=
for attempt in $(seq 1 30); do
  proof_url="$(sed -n 's/^ProofMargin running at //p' "$proof_dir/server.log")"
  [ -z "$proof_url" ] || break
  sleep 1
done
if [ -z "$proof_url" ]; then
  cat "$proof_dir/server.log"
  exit 1
fi
proof_browser "-s=$proof_session" open "$proof_url" --browser="${PROOFMARGIN_BROWSER:-chrome}"
proof_browser "-s=$proof_session" run-code --filename "$proof_dir/browser_smoke.cjs"
