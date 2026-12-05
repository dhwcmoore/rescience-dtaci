# What Coverage Leaves Open

This package contains the code for the checkpoint-based analyses in
Duston Moore's reproduction report of the stock-volatility experiment
of Gibbs and Candès (2024).

## Run from the saved checkpoints

Use Python 3 and a virtual environment. Install the dependencies and place
the review-input archive next to this directory.

    python3 -m venv .venv
    . .venv/bin/activate
    python -m pip install -r requirements.txt
    bash run-audit.sh ../dtaci-review-inputs.zip ./run-output

Choose a new output directory. The runner executes the decision-rule
audit, replays DtACI and AgACI, regenerates the paired block bootstrap,
and compares the regenerated results with the archived tables.

The input is the separate file dtaci-review-inputs.zip. Its SHA-256 is:

    6fd2c1eb63bff5eb90a6420243293bfe2d58d18acabf6c3ac4d08133dadc73b4

It contains the original four-stock forecast checkpoint and daily notebook
outcomes, the reconstructed four-stock intervals, the S&P 500 interval
export, and a copy of the original notebook and its three R scripts.
The audit reads the archive directly.

## Getting the input archive

The archive is deposited on Zenodo at
[doi:10.5281/zenodo.24851416](https://doi.org/10.5281/zenodo.24851416).
Its files are restricted because it includes third-party material that is
not openly licensed: the original notebook and R scripts of Gibbs and
Candès, and values derived from S&P 500 index data. Reviewers and
researchers checking the analyses can request access on the Zenodo record
page. After downloading, confirm the SHA-256 above before running the audit.

The paper is available at
[doi:10.5281/zenodo.24850844](https://doi.org/10.5281/zenodo.24850844).

## What each script does

| Script | Result |
| --- | --- |
| code/dtaci-decision-audit.py | Checks interval exports, compares direct and notebook membership, diagnoses ties, and prints the two AgACI S&P 500 widths. |
| code/dtaci-closed-replay.py | Reproduces the notebook-rule DtACI and AgACI decisions and regenerates trajectories with closed membership driving the updates. |
| code/dtaci-paired-bootstrap.py | Computes paired circular block-bootstrap intervals on the closed-update trajectories. |
| code/check-results.py | Checks five regenerated tables against the saved reference CSVs. |
| code/dtaci-followup-audit.R | Optional earlier R reconstruction, including the seeded MVP comparison. Run from the original project root with that project's saved inputs and upstream R scripts. |

The expected directory contains the reference outputs, including the two
dated AgACI widths. The mechanism protocol documents proposed future
experiments. It does not report mechanism-test results.

## Scope and original sources

The one-command runner starts from saved forecasts and interval exports.
It does not regenerate the upstream rolling GARCH fits or the S&P 500
fits from raw prices. The original notebook and four stock CSVs are
available at the pinned [DtACI commit](https://github.com/isgibbs/DtACI/tree/1288af7929c7d5c741735f4194272e9b3d9ffb39).
The extension uses the [FRED SP500 series](https://fred.stlouisfed.org/series/SP500).
The journal Markdown manuscript and its metadata are separate from this
code package.

## Licence

Copyright (c) 2026 Duston Moore. The code and reference outputs in this
repository are released under the MIT License; see [LICENSE](LICENSE).
The input archive on Zenodo is not covered by this licence.
