"""Compare regenerated summary tables with the archived results."""
from pathlib import Path
import sys

import pandas as pd
from pandas.testing import assert_frame_equal

expected, output = map(Path, sys.argv[1:])
checks = {
    "decision-rule-counts.csv": "decision-audit/decision-rule-counts.csv",
    "decision-rule-dates.csv": "decision-audit/decision-rule-dates.csv",
    "three-procedure-summary.csv": "closed-replay/three-procedure-summary.csv",
    "beta-replay-summary.csv": "closed-replay/beta-replay-summary.csv",
    "closed-replay-paired.csv": "closed-replay/closed-replay-paired.csv",
    "dtaci-paired-bootstrap.csv": "dtaci-paired-bootstrap.csv",
}
for name, result in checks.items():
    assert_frame_equal(pd.read_csv(expected / name), pd.read_csv(output / result),
                       check_exact=False, rtol=1e-10, atol=1e-12)
    print(f"Verified {name}")
