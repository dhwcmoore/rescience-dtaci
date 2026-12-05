"""Audit exports from dtaci-review-inputs.zip. Requires numpy, pandas and rdata."""
import argparse
import io
from pathlib import Path
import zipfile
import numpy as np
import pandas as pd
import rdata

parser = argparse.ArgumentParser()
parser.add_argument("bundle", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
args.output.mkdir(parents=True, exist_ok=False)

with zipfile.ZipFile(args.bundle) as z:
    def csv(name):
        return pd.read_csv(z.open(name), float_precision="round_trip")
    all_rows = csv("FourStockDirectAudit/daily-direct-intervals.csv")
    sp = csv("Extension-SP500-2018-2025/sp500-daily-intervals.csv")
    checkpoint = rdata.read_rds(io.BytesIO(z.read(
        "ReplicationAnalysis-20261204-0956/rolling_scores_forecasts.rds")))

assert len(all_rows) == 339216 and len(sp) == 3040
for data, keys in [(all_rows, ["stock", "date", "score", "method", "seed"]),
                   (sp, ["date", "score", "method"])]:
    assert not data.duplicated(keys).any()
    bounded = data.kind.eq("bounded")
    unbounded = data.kind.eq("unbounded")
    empty = data.kind.eq("empty")
    assert np.array_equal(unbounded, data.level.le(0))
    assert np.array_equal(empty, data.level.ge(1))
    assert np.all(data.lower[bounded] >= 0)
    assert np.all(data.upper[bounded] >= data.lower[bounded])
    assert np.all(data.lower[unbounded] == 0)
    assert np.all(np.isposinf(data.upper[unbounded]))
    assert data.loc[empty, ["lower", "upper"]].isna().all().all()
    width = "width" if "width" in data else "bounded_width"
    assert np.allclose(data[width][bounded], data.upper[bounded] - data.lower[bounded],
                       rtol=1e-12, atol=1e-15)
    hit = unbounded | (bounded & data.actual.ge(data.lower) & data.actual.le(data.upper))
    assert np.array_equal(hit, data.direct_hit)

audit = []
lookback = int(checkpoint["lookback"][0])
for (stock, score), data in all_rows.groupby(["stock", "score"]):
    series = checkpoint["scores_and_forecasts"][stock][score]
    scores = np.asarray(series["scores"])
    variances = np.asarray(series["one_step_ahead_variance"])
    actual = np.asarray(checkpoint["return_series"][stock])[-len(scores):] ** 2
    raw_dates = pd.to_datetime(checkpoint["raw_dates_descending"][stock][::-1],
                               format="%m/%d/%y")[-(len(scores)-1):].strftime("%Y-%m-%d")
    groups = [g.sort_values("date") for _, g in data.groupby(["method", "seed"])]
    for g in groups:
        assert np.array_equal(g.date, raw_dates)
        assert np.allclose(g.variance, variances[1:], rtol=1e-13, atol=0)
        assert np.allclose(g.actual, actual[1:], rtol=1e-13, atol=0)
    levels = np.array([g.level for g in groups]).T
    strict = np.zeros(levels.shape, dtype=bool)
    closed = strict.copy()
    approx = strict.copy()
    quantiles = np.full(levels.shape, np.nan)
    for j, level in enumerate(levels):
        i = j + 1
        history = np.sort(scores[max(0, i-lookback):i])
        current = scores[i]
        def quantile(prob):
            index = prob * (len(history) - 1)
            lo = np.floor(index).astype(int)
            hi = np.ceil(index).astype(int)
            weight = index - lo
            return (1-weight) * history[lo] + weight * history[hi]
        low, high = 0., 1.
        for _ in range(10):
            mid = (low+high)/2
            if quantile(1-mid) > current:
                low = mid
            else:
                high = mid
        approx[j] = level <= (low+high)/2
        interior = (level > 0) & (level < 1)
        q = quantile(1-level[interior])
        strict[j] = closed[j] = level <= 0
        strict[j, interior] = current < q
        closed[j, interior] = current <= q
        quantiles[j, interior] = q
    for k,g in enumerate(groups):
        g = g.copy()
        g["closed_score_hit"] = closed[:,k]
        g["strict_score_hit"] = strict[:,k]
        g["recreated_beta_hit"] = approx[:,k]
        g["score_value"] = scores[1:]
        g["score_quantile"] = quantiles[:,k]
        audit.append(g)
audit = pd.concat(audit, ignore_index=True)
focus = audit[audit.seed.isin([0, 2026])].copy()
focus["direct_only"] = focus.direct_hit & ~focus.notebook_hit
focus["notebook_only"] = ~focus.direct_hit & focus.notebook_hit
focus["direct_only_zero"] = focus.direct_only & focus.actual.eq(0)
focus["strict_closed_difference"] = focus.strict_score_hit != focus.closed_score_hit
focus["strict_beta_difference"] = focus.strict_score_hit != focus.notebook_hit
focus["direct_score_difference"] = focus.direct_hit != focus.closed_score_hit
focus["beta_recreation_difference"] = focus.recreated_beta_hit != focus.notebook_hit

columns = ["direct_only", "notebook_only", "direct_only_zero",
           "strict_closed_difference", "strict_beta_difference",
           "direct_score_difference", "beta_recreation_difference"]
summary = focus.groupby(["stock", "method", "score"])[columns].sum()
summary.to_csv(args.output/"decision-rule-counts.csv")
focus[focus.direct_only | focus.notebook_only].to_csv(
    args.output/"decision-rule-dates.csv", index=False)
print(summary.groupby("score").sum().to_string())
for score, g in focus.groupby("score"):
    z = g[g.direct_only_zero]
    print(score, "direct-only zero ties with quantile 1", sum(z.score_quantile == 1),
          "of", len(z))
ag = sp[sp.method.eq("AgACI")]
dates = ag[ag.score.eq("unnormalized") & ag.kind.eq("unbounded")].date
print(ag[ag.score.eq("normalized") & ag.date.isin(dates)]
      [["date", "bounded_width"]].to_string(index=False, float_format=lambda v: f"{v:.15g}"))
