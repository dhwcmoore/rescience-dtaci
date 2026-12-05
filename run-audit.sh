#!/usr/bin/env bash
set -euo pipefail
root=$(cd -- "$(dirname -- "$0")" && pwd)
if [ "$#" -ne 2 ]; then
  printf 'Usage: %s /path/to/dtaci-review-inputs.zip /path/to/new-output-directory\n' "$0" >&2
  exit 2
fi
bundle=$(realpath -e -- "$1")
output=$(realpath -m -- "$2")
python_bin=${PYTHON:-python3}
mkdir -- "$output"
"$python_bin" "$root/code/dtaci-decision-audit.py" "$bundle" "$output/decision-audit"
"$python_bin" "$root/code/dtaci-closed-replay.py" "$bundle" "$output/closed-replay"
"$python_bin" "$root/code/dtaci-paired-bootstrap.py" \
  "$output/closed-replay/closed-replay-daily.csv" "$output/dtaci-paired-bootstrap.csv"
"$python_bin" "$root/code/check-results.py" "$root/expected" "$output"
