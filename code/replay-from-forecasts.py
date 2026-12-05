"""Replay DtACI and AgACI from a forecast checkpoint and compare with the archive.

Usage: python replay-from-forecasts.py forecasts.rds expected_directory output_directory

The checkpoint is the file written by regenerate-forecasts.R from the public
DtACI repository. This script needs no restricted input. It reuses the replay
functions of dtaci-closed-replay.py, rebuilds the notebook-rule, fixed-level
and closed-update summaries, the jointly bounded comparison and the daily file
read by dtaci-paired-bootstrap.py, and compares the regenerated forecasts with
the forecast values recorded in expected/decision-rule-dates.csv.

Dependencies: numpy, pandas, rdata.
Copyright (c) 2026 Duston Moore. MIT License; see LICENSE.
"""
import argparse
import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
import rdata

here = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("closed_replay", here / "dtaci-closed-replay.py")
closed_replay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(closed_replay)
replay, membership = closed_replay.replay, closed_replay.membership


def fixed_level_closed_hits(scores, cap, levels):
    """Closed membership of each outcome at the notebook's own levels."""
    hits = np.zeros(len(levels), dtype=bool)
    for t in range(1, len(scores)):
        history = np.sort(scores[max(0, t - cap):t])
        hits[t - 1] = bool(membership(history, scores[t], levels[t - 1]))
    return hits


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("forecasts", type=Path)
    parser.add_argument("expected", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    x = rdata.read_rds(args.forecasts)
    cap = int(np.asarray(x["lookback"]).ravel()[0])

    rows, forecast_rows = [], []
    for stock, pair in x["scores_and_forecasts"].items():
        returns = np.asarray(x["return_series"][stock])
        normalized_variance = np.asarray(pair["normalized"]["one_step_ahead_variance"])
        assert np.array_equal(normalized_variance,
                              np.asarray(pair["unnormalized"]["one_step_ahead_variance"]))
        for score in ("normalized", "unnormalized"):
            values = np.asarray(pair[score]["scores"])
            n = len(values) - 1
            variance = normalized_variance[1:]
            actual = returns[-n:] ** 2
            dates = pd.to_datetime(np.asarray(x["raw_dates_descending"][stock])[::-1],
                                   format="%m/%d/%y")[-n:].strftime("%Y-%m-%d")
            forecast_rows.append(pd.DataFrame(dict(stock=stock, score=score, date=dates,
                variance=variance, actual=actual, score_value=values[1:])))
            for method in ("DtACI", "AgACI"):
                old_level, old_hit, _ = replay(values, cap, method, False)
                level, hit, radius = replay(values, cap, method, True)
                if score == "normalized":
                    radius = radius * variance
                bounded = (level > 0) & (level < 1)
                lower = np.where(level <= 0, 0, np.maximum(0, variance - radius))
                upper = np.where(level <= 0, np.inf, variance + radius)
                rows.append(pd.DataFrame(dict(stock=stock, score=score, method=method,
                    date=dates, level=level, hit=hit, unbounded=level <= 0,
                    empty=level >= 1, lower=lower, upper=upper,
                    width=np.where(bounded, upper - lower, np.nan),
                    notebook_hit=old_hit,
                    fixed_level_closed_hit=fixed_level_closed_hits(values, cap, old_level),
                    notebook_unbounded=old_level <= 0)))

    d = pd.concat(rows, ignore_index=True)
    summary = d.groupby(["stock", "method", "score"]).agg(
        dates=("hit", "size"), notebook_hits=("notebook_hit", "sum"),
        fixed_level_closed_hits=("fixed_level_closed_hit", "sum"),
        closed_replay_hits=("hit", "sum"), notebook_unbounded=("notebook_unbounded", "sum"),
        closed_replay_unbounded=("unbounded", "sum"), closed_replay_empty=("empty", "sum"))
    paired = []
    for (stock, method), g in d.groupby(["stock", "method"]):
        a, b = [g[g.score.eq(s)].reset_index(drop=True) for s in ("normalized", "unnormalized")]
        assert a.date.equals(b.date)
        common = a.width.notna() & b.width.notna()
        unnorm_open = b.unbounded & a.width.notna()
        paired.append(dict(stock=stock, method=method, jointly_bounded=sum(common),
            normalized_hits=sum(a.hit[common]), unnormalized_hits=sum(b.hit[common]),
            normalized_narrower=sum(a.width[common] < b.width[common]),
            unnormalized_narrower=sum(b.width[common] < a.width[common]),
            unnormalized_only_unbounded=sum(unnorm_open),
            normalized_hits_on_those_days=sum(a.hit[unnorm_open])))
    paired = pd.DataFrame(paired)
    d.drop(columns=["notebook_hit", "fixed_level_closed_hit", "notebook_unbounded"]).to_csv(
        args.output / "closed-replay-daily.csv", index=False)
    summary.to_csv(args.output / "three-procedure-summary.csv")
    paired.to_csv(args.output / "closed-replay-paired.csv", index=False)

    # Forecast agreement on the dated rows recorded in the archive's audit.
    forecasts = pd.concat(forecast_rows, ignore_index=True)
    recorded = pd.read_csv(args.expected / "decision-rule-dates.csv", float_precision="round_trip")
    recorded = recorded[["stock", "date", "score", "variance", "actual", "score_value"]].drop_duplicates()
    joined = recorded.merge(forecasts, on=["stock", "date", "score"], suffixes=("_archive", ""))
    assert len(joined) == len(recorded), "some recorded dates are missing from the checkpoint"
    agreement = pd.DataFrame([dict(quantity=q, rows=len(joined),
        max_relative_difference=float(np.max(np.abs(joined[q] - joined[q + "_archive"]) /
                                             np.maximum(np.abs(joined[q + "_archive"]), 1e-300))))
        for q in ("variance", "actual", "score_value")])
    agreement.to_csv(args.output / "forecast-agreement.csv", index=False)
    print(agreement.to_string(index=False))

    # Compare the regenerated counts with the archived tables.
    differences = []
    for name, keys in [("three-procedure-summary.csv", ["stock", "method", "score"]),
                       ("closed-replay-paired.csv", ["stock", "method"])]:
        old = pd.read_csv(args.expected / name).set_index(keys).sort_index()
        new = pd.read_csv(args.output / name).set_index(keys).sort_index()
        assert old.index.equals(new.index) and list(old.columns) == list(new.columns)
        delta = (new - old).stack()
        for (index, column), value in delta[delta != 0].items():
            differences.append(dict(table=name, row=" / ".join(map(str, index)), column=column,
                                    archived=old.loc[index, column], regenerated=new.loc[index, column]))
    differences = pd.DataFrame(differences, columns=["table", "row", "column", "archived", "regenerated"])
    differences.to_csv(args.output / "count-differences.csv", index=False)
    print(summary.groupby(["method", "score"])[["notebook_unbounded", "closed_replay_unbounded"]].sum())
    if len(differences):
        print(f"{len(differences)} regenerated counts differ from the archive:")
        print(differences.to_string(index=False))
    else:
        print("Every regenerated count matches the archived tables.")


if __name__ == "__main__":
    main()
