# What Coverage Leaves Open

This repository contains the code and the article for Duston Moore's
ReScience C replication of the stock-volatility experiment of Gibbs and
Candès (2024), "Conformal Inference for Online Prediction with Arbitrary
Distribution Shifts", *Journal of Machine Learning Research* 25(162).

The preprint is on Zenodo. Version 3 is at
[doi:10.5281/zenodo.24990395](https://doi.org/10.5281/zenodo.24990395), and
[doi:10.5281/zenodo.24850843](https://doi.org/10.5281/zenodo.24850843)
always resolves to the latest version.

There are two ways to rerun the analyses. The first starts from the public
price files and needs no restricted input. The second starts from the saved
inputs of the original runs and also covers the S&P 500 extension.

## Requirements

Python 3.11 or later (the reported runs used Python 3.13) with the packages
in `requirements.txt`:

    python3 -m venv .venv
    . .venv/bin/activate
    python -m pip install -r requirements.txt

The public route also needs git and R (tested with R 4.3.3) with the
packages `rugarch` (version 1.5-6, as in the original runs) and `jsonlite`:

    Rscript -e 'install.packages(c("rugarch", "jsonlite"))'

## Route 1: from the public price files

    bash run-from-public.sh ./public-run

The script clones https://github.com/isgibbs/DtACI at commit
`1288af7929c7d5c741735f4194272e9b3d9ffb39`, checks the SHA-256 of the
notebook and the four price files, and refits the 21,205 rolling GARCH models
by evaluating the authors' own score function from the notebook. It then
replays DtACI and AgACI under the notebook's rule and under closed membership,
recomputes the block bootstrap, and compares the results with the reference
tables in `expected/`. The refits take about 15 minutes on two cores. No code
or data from the upstream repository is copied into this one.

## Route 2: from the saved inputs

    bash run-audit.sh ../dtaci-review-inputs.zip ./run-output

Choose a new output directory. The runner executes the decision-rule audit,
replays DtACI and AgACI with notebook, exact strict and exact closed beta,
regenerates the paired block bootstrap, and compares
the regenerated results with the archived tables.

The input is the separate file dtaci-review-inputs.zip. Its SHA-256 is:

    6fd2c1eb63bff5eb90a6420243293bfe2d58d18acabf6c3ac4d08133dadc73b4

It contains the original four-stock forecast checkpoint and daily notebook
outcomes, the reconstructed four-stock intervals, the S&P 500 interval
export, and a copy of the original notebook and its three R scripts.
The audit reads the archive directly.

The archive is deposited on Zenodo at
[doi:10.5281/zenodo.24851416](https://doi.org/10.5281/zenodo.24851416).
Its files are restricted because it includes third-party material that is
not openly licensed: the original notebook and R scripts of Gibbs and
Candès, which their repository publishes without a licence, and values
derived from S&P 500 index data, which S&P Dow Jones Indices does not permit
to be redistributed without permission. Reviewers and researchers checking
the analyses can request access on the Zenodo record page. After
downloading, confirm the SHA-256 above before running the audit.

## What each script does

| Script | Result |
| --- | --- |
| run-from-public.sh | Route 1: clones the pinned upstream commit, refits the forecasts, replays and compares. |
| code/regenerate-forecasts.R | Refits the rolling GARCH forecasts with the authors' score function and writes a checkpoint. |
| code/replay-from-forecasts.py | Rebuilds the three-procedure summary, the jointly bounded comparison and the daily closed-update file from a checkpoint, and reports any difference from `expected/`. |
| run-audit.sh | Route 2: runs the four scripts below on the saved inputs. |
| code/dtaci-decision-audit.py | Checks interval exports, compares direct and notebook membership, diagnoses ties, and prints the two AgACI S&P 500 widths. |
| code/dtaci-closed-replay.py | Reproduces the notebook-rule DtACI and AgACI decisions and regenerates trajectories with closed membership driving the updates. |
| code/dtaci-paired-bootstrap.py | Computes paired circular block-bootstrap intervals on the closed-update trajectories. |
| code/check-results.py | Checks five regenerated tables against the saved reference CSVs. |
| code/dtaci-followup-audit.R | Optional earlier R reconstruction, including the seeded MVP comparison. Run from the original project root with that project's saved inputs and upstream R scripts. |

The saved-input replay writes the three-arm comparison to
`closed-replay/beta-replay-summary.csv`. The two contrasts changed 46 and
202 daily coverage decisions, respectively, over 84,804 evaluations.

The expected directory contains the reference outputs, including the two
dated AgACI widths. The mechanism protocol documents proposed future
experiments. It does not report mechanism-test results.

## The article

The `article` directory holds the ReScience C article: `metadata.yaml`,
`content.tex` and the journal's template. To rebuild `article.pdf`, run
`make` there; this needs XeLaTeX, biber, Python 3 with PyYAML and
python-dateutil, and an `en_US.UTF-8` locale.

## Scope and original sources

The original notebook and four stock CSVs are available at the pinned
[DtACI commit](https://github.com/isgibbs/DtACI/tree/1288af7929c7d5c741735f4194272e9b3d9ffb39).
The extension uses the [FRED SP500 series](https://fred.stlouisfed.org/series/SP500),
which FRED serves for the most recent ten years only.

## Licence

Copyright (c) 2026 Duston Moore. The code and reference outputs in this
repository are released under the MIT License; see [LICENSE](LICENSE).
The article text and figure in `article/` are released under the Creative
Commons Attribution 4.0 International licence. The ReScience template files
in `article/` keep their own licences: GPL version 3 or later for the
template (see `article/COPYING`), and the licence file in each font folder
for the fonts.
The input archive on Zenodo is not covered by these licences.
