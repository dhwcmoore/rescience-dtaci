#!/usr/bin/env bash
# Rebuild the four-stock results from the public DtACI repository alone.
# Usage: bash run-from-public.sh /path/to/new-output-directory
# Needs git, R with rugarch and jsonlite, and the Python packages in
# requirements.txt. The GARCH refits take about 15 minutes on two cores.
set -euo pipefail
root=$(cd -- "$(dirname -- "$0")" && pwd)
if [ "$#" -ne 1 ]; then
  printf 'Usage: %s /path/to/new-output-directory\n' "$0" >&2
  exit 2
fi
output=$(realpath -m -- "$1")
commit=1288af7929c7d5c741735f4194272e9b3d9ffb39
python_bin=${PYTHON:-python3}
mkdir -- "$output"

git clone --quiet https://github.com/isgibbs/DtACI "$output/DtACI"
git -C "$output/DtACI" -c advice.detachedHead=false checkout --quiet "$commit"
Rscript "$root/code/regenerate-forecasts.R" "$output/DtACI" "$output/forecasts.rds"
"$python_bin" "$root/code/replay-from-forecasts.py" \
  "$output/forecasts.rds" "$root/expected" "$output/replay"
"$python_bin" "$root/code/dtaci-paired-bootstrap.py" \
  "$output/replay/closed-replay-daily.csv" "$output/replay/dtaci-paired-bootstrap.csv"
"$python_bin" - "$root/expected" "$output/replay" <<'EOF'
import sys
from pathlib import Path
import pandas as pd
expected, output = map(Path, sys.argv[1:])
counts = pd.read_csv(output / "count-differences.csv")
old = pd.read_csv(expected / "dtaci-paired-bootstrap.csv")
new = pd.read_csv(output / "dtaci-paired-bootstrap.csv")
try:
    pd.testing.assert_frame_equal(old, new, check_exact=False, rtol=1e-10, atol=1e-12)
    bootstrap = True
except AssertionError:
    bootstrap = False
print(f"Counts matching the archive: {'all' if counts.empty else f'all but {len(counts)}'}")
print(f"Block bootstrap matching the archive: {'yes' if bootstrap else 'no'}")
EOF
