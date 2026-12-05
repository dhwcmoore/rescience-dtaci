"""Circular paired moving-block bootstrap of closed-update coverage gaps."""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("daily", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
if args.output.exists():
    raise FileExistsError(args.output)
days = pd.read_csv(args.daily)
rng = np.random.default_rng(20261204)
replicates = 4000
rows = []

def block_sums(values, length):
    extended = np.r_[values, values[:length - 1]]
    prefix = np.r_[0, np.cumsum(extended)]
    ends = np.arange(len(values)) + length
    return prefix[ends] - prefix[ends - length]

for (stock, method), group in days.groupby(["stock", "method"]):
    a, b = [group[group.score.eq(s)].sort_values("date").reset_index(drop=True)
            for s in ("normalized", "unnormalized")]
    assert not a.date.duplicated().any() and a.date.equals(b.date)
    assert a.hit.isin([True, False]).all() and b.hit.isin([True, False]).all()
    eligible = (a.width.notna() & b.width.notna()).to_numpy().astype(int)
    diff = (a.hit.to_numpy().astype(int) - b.hit.to_numpy().astype(int)) * eligible
    n = len(diff)
    for length in (10, 20, 60):
        complete, remainder = divmod(n, length)
        starts = rng.integers(n, size=(replicates, complete + bool(remainder)))
        hit_sum = block_sums(diff, length)[starts[:, :complete]].sum(axis=1)
        eligible_sum = block_sums(eligible, length)[starts[:, :complete]].sum(axis=1)
        if remainder:
            hit_sum += block_sums(diff, remainder)[starts[:, -1]]
            eligible_sum += block_sums(eligible, remainder)[starts[:, -1]]
        assert np.all(eligible_sum > 0)
        lo, hi = np.quantile(100 * hit_sum / eligible_sum, [.025, .975])
        rows.append(dict(stock=stock, method=method, jointly_bounded=eligible.sum(),
                         gap_pp=100 * diff.sum() / eligible.sum(),
                         block_days=length, lo_pp=lo, hi_pp=hi))
out = pd.DataFrame(rows)
assert len(out) == 24
out.to_csv(args.output, index=False)
print(out.round(3).to_string(index=False))
