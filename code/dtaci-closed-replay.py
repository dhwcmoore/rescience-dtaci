"""Compare three four-stock DtACI and AgACI beta update rules.
Usage: python dtaci-closed-replay.py dtaci-review-inputs.zip output_directory
Dependencies: numpy, pandas, rdata.
"""
import argparse
import io
from pathlib import Path
import zipfile

import numpy as np
import pandas as pd
import rdata

GAMMAS = np.array([.001, .002, .004, .008, .016, .032, .064, .128])
TARGET = .1

def quantile(history, probability):
    index = np.asarray(probability) * (len(history) - 1)
    left = index.astype(int)
    right = np.ceil(index).astype(int)
    weight = index - left
    return (1 - weight) * history[left] + weight * history[right]

def exact_beta(history, score, *, closed):
    # Closed membership begins at the first quantile reaching the score.
    # Strict membership begins beyond the last quantile equalling the score.
    i = np.searchsorted(history, score, side="left" if closed else "right")
    if i == 0:
        return 1.
    if i == len(history):
        return 0.
    fraction = (score - history[i-1]) / (history[i] - history[i-1])
    return 1 - (i - 1 + fraction) / (len(history) - 1)

def notebook_beta(history, score):
    low, high = 0., 1.
    for _ in range(10):
        mid = (low + high) / 2
        if quantile(history, 1 - mid) > score:
            low = mid
        else:
            high = mid
    return (low + high) / 2

def membership(history, score, alpha):
    return (alpha <= 0) | ((alpha < 1) &
            (score <= quantile(history, np.clip(1 - alpha, 0, 1))))

def replay(scores, cap, method, closed):
    rule = "closed" if closed else "notebook"
    return replay_with_beta(scores, cap, method, rule)[:3]


def replay_with_beta(scores, cap, method, rule):
    a = np.full(len(GAMMAS), TARGET)
    p = np.full(len(a), 1 / len(a))
    sum_sq = np.zeros_like(a)
    eta = np.zeros_like(a)
    losses = np.zeros_like(a)
    maximum = np.zeros_like(a)
    levels, hits, radii, betas = [], [], [], []
    for t in range(1, len(scores)):
        h = np.sort(scores[max(0, t-cap):t])
        y = scores[t]
        level = np.dot(p, a)
        if rule == "notebook":
            beta = notebook_beta(h, y)
            hit = level <= beta
            expert_hit = a <= beta
        elif rule == "strict":
            beta = exact_beta(h, y, closed=False)
            # A strict quantile hit excludes the analytic boundary itself.
            # Preserve the full range at alpha <= 0 and the empty set at >= 1.
            hit = (level <= 0) or (level < beta)
            expert_hit = (a <= 0) | (a < beta)
        else:
            beta = exact_beta(h, y, closed=True)
            hit = membership(h, y, level)
            expert_hit = membership(h, y, a)
        betas.append(beta)
        levels.append(level)
        hits.append(hit)
        radii.append(quantile(h, 1-level) if 0 < level < 1 else np.nan)
        if method == "DtACI":
            u = beta - a
            loss = TARGET*u - np.minimum(u, 0)
            weight = p * np.exp(-2.72 * loss)
            p = .999 * weight / weight.sum() + .001 / len(a)
            p /= p.sum()
        else:
            loss = (float(not hit) - TARGET) * (a - level)
            sum_sq += loss**2
            maximum = np.maximum(maximum, abs(loss))
            ev = 2**(np.ceil(np.log2(maximum + .001)) + 1)
            losses += .5 * (loss*(1 + eta*loss) + ev*(eta*loss > .5))
            with np.errstate(divide="ignore"):
                eta = np.minimum(1/ev, np.sqrt(np.log(len(a))/sum_sq))
            weight = eta * np.exp(-eta*losses + np.max(eta*losses))
            p = weight / weight.sum()
        a += GAMMAS * (TARGET - ~expert_hit)
    return tuple(np.asarray(series) for series in (levels, hits, radii, betas))

def main():
    p = argparse.ArgumentParser()
    p.add_argument("bundle", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    with zipfile.ZipFile(args.bundle) as z:
        x = rdata.read_rds(io.BytesIO(z.read(
            "ReplicationAnalysis-20261204-0956/rolling_scores_forecasts.rds")))
        saved = pd.read_csv(z.open("FourStockDirectAudit/daily-direct-intervals.csv"),
                            float_precision="round_trip")
    saved = saved[saved.method.isin(["DtACI", "AgACI"])]
    rows = []
    worst_level_delta = 0.
    for (stock, score, method), old in saved.groupby(["stock", "score", "method"]):
        old = old.sort_values("date")
        data = x["scores_and_forecasts"][stock][score]
        values = np.asarray(data["scores"])
        variance = np.asarray(data["one_step_ahead_variance"])[1:]
        actual = np.asarray(x["return_series"][stock])[-len(old):]**2
        dates = pd.to_datetime(x["raw_dates_descending"][stock][::-1],
                                format="%m/%d/%y")[-len(old):].strftime("%Y-%m-%d")
        assert np.array_equal(dates, old.date)
        assert np.allclose(variance, old.variance, rtol=1e-13, atol=0)
        assert np.allclose(actual, old.actual, rtol=1e-13, atol=0)
        old_level, old_hit, _, old_beta = replay_with_beta(values, int(x["lookback"][0]), method, "notebook")
        assert np.array_equal(old_hit, old.notebook_hit), (stock, score, method)
        delta = np.max(abs(old_level-old.level))
        assert delta < 1e-10
        worst_level_delta = max(worst_level_delta, delta)
        level, hit, radius, closed_beta = replay_with_beta(values, int(x["lookback"][0]), method, "closed")
        strict_level, strict_hit, strict_radius, strict_beta = replay_with_beta(values, int(x["lookback"][0]), method, "strict")
        if score == "normalized":
            radius *= variance
            strict_radius *= variance
        bounded = (level > 0) & (level < 1)
        lower = np.where(level <= 0, 0, np.maximum(0, variance-radius))
        upper = np.where(level <= 0, np.inf, variance+radius)
        direct_hit = (level <= 0) | (bounded & (actual >= lower) & (actual <= upper))
        # A difference between score-space membership and interval arithmetic
        # is permissible only at floating-point endpoint precision.
        assert np.all(np.isclose(actual[hit != direct_hit],
                                 lower[hit != direct_hit], rtol=1e-12, atol=1e-15) |
                      np.isclose(actual[hit != direct_hit],
                                 upper[hit != direct_hit], rtol=1e-12, atol=1e-15))
        strict_width = variance + strict_radius - np.maximum(0, variance-strict_radius)
        rows.append(pd.DataFrame(dict(stock=stock, score=score, method=method,
            date=dates, level=level, hit=hit, unbounded=level<=0,
            empty=level>=1, lower=lower, upper=upper,
            width=np.where(bounded, upper-lower, np.nan),
            notebook_beta=old_beta, strict_beta=strict_beta, closed_beta=closed_beta,
            notebook_level=old_level, strict_level=strict_level, strict_hit=strict_hit,
            strict_width=strict_width,
            strict_unbounded=strict_level<=0, strict_empty=strict_level>=1,
            search_changed_hit=old_hit != strict_hit,
            membership_changed_hit=strict_hit != hit,
            notebook_hit=old.notebook_hit.to_numpy(),
            fixed_level_closed_hit=old.direct_hit.to_numpy(),
            notebook_unbounded=old.kind.eq("unbounded").to_numpy())))
    d = pd.concat(rows, ignore_index=True)
    summary = d.groupby(["stock","method","score"]).agg(
        dates=("hit","size"), notebook_hits=("notebook_hit","sum"),
        fixed_level_closed_hits=("fixed_level_closed_hit","sum"),
        strict_replay_hits=("strict_hit","sum"), strict_replay_unbounded=("strict_unbounded","sum"),
        strict_replay_empty=("strict_empty","sum"),
        search_changed_hit_days=("search_changed_hit","sum"),
        membership_changed_hit_days=("membership_changed_hit","sum"),
        closed_replay_hits=("hit","sum"), notebook_unbounded=("notebook_unbounded","sum"),
        closed_replay_unbounded=("unbounded","sum"), closed_replay_empty=("empty","sum"))
    paired = []
    for (stock,method),g in d.groupby(["stock","method"]):
        a,b = [g[g.score.eq(s)].reset_index(drop=True) for s in ("normalized","unnormalized")]
        assert a.date.equals(b.date)
        common = a.width.notna() & b.width.notna()
        unnorm_open = b.unbounded & a.width.notna()
        paired.append(dict(stock=stock, method=method, jointly_bounded=sum(common),
            normalized_hits=sum(a.hit[common]), unnormalized_hits=sum(b.hit[common]),
            normalized_narrower=sum(a.width[common]<b.width[common]),
            unnormalized_narrower=sum(b.width[common]<a.width[common]),
            unnormalized_only_unbounded=sum(unnorm_open),
            normalized_hits_on_those_days=sum(a.hit[unnorm_open])))
    paired = pd.DataFrame(paired)
    print(f"Notebook replay reproduced every archived adaptive hit; maximum level delta {worst_level_delta:.3g}")
    print(summary.to_string())
    print(paired.to_string(index=False))
    d.to_csv(args.output/"closed-replay-daily.csv",index=False)
    summary.to_csv(args.output/"beta-replay-summary.csv")
    summary[["dates", "notebook_hits", "fixed_level_closed_hits", "closed_replay_hits",
             "notebook_unbounded", "closed_replay_unbounded", "closed_replay_empty"]].to_csv(
                 args.output/"three-procedure-summary.csv")
    paired.to_csv(args.output/"closed-replay-paired.csv",index=False)

if __name__ == "__main__":
    main()
