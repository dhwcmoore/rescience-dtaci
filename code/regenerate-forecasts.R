# Regenerate the rolling GARCH scores and variance forecasts of the original
# stock-volatility experiment from the public DtACI repository.
#
# Usage: Rscript regenerate-forecasts.R /path/to/DtACI-checkout output.rds
#
# The checkout must be https://github.com/isgibbs/DtACI at commit
# 1288af7929c7d5c741735f4194272e9b3d9ffb39. The script checks the SHA-256 of
# the notebook and the four price files, then evaluates the authors' own code
# from VolatilityExperiment.ipynb: the score function from cell 1 and the
# return preparation from cell 2. No code from that repository is copied here.
#
# The notebook fits the GARCH model twice per stock, once for each score. The
# two fits use identical data and settings, and the saved forecasts of the
# original run agree exactly across scores, so this script fits once and forms
# the unnormalised score from the same forecast with the notebook's formula.
#
# Requires R with rugarch (the reported run used rugarch 1.5-6), jsonlite and
# parallel. Set DTACI_CORES to choose the number of worker processes.
#
# Copyright (c) 2026 Duston Moore. MIT License; see LICENSE.

suppressPackageStartupMessages({
  library(rugarch)
  library(jsonlite)
  library(parallel)
})

args <- commandArgs(trailingOnly = TRUE)
if (length(args) != 2) {
  stop("Usage: Rscript regenerate-forecasts.R /path/to/DtACI-checkout output.rds")
}
upstream <- normalizePath(args[1], mustWork = TRUE)
output <- args[2]
if (file.exists(output)) stop("Output already exists: ", output)

expected_sha256 <- c(
  "VolatilityExperiment.ipynb" =
    "3ed2e6441951e2b6a42e7481602c1591006b28cac33bea87e572ee753cf3c445",
  "MajorDailyReturns/AMDDailyPrices.csv" =
    "395d2bc1b154ae69c64b834f9428cd7d34f533ccf1264f1c0098f3db02ed0cd0",
  "MajorDailyReturns/BlackberryDailyPrices.csv" =
    "618dd0ded6252b54f0e7fdbf2833213488ee1344a5e4a96423ada85f86d704e9",
  "MajorDailyReturns/FannieMaeDailyPrices.csv" =
    "13144b3f2ec92299c8a030da176961546a2a87b163805679ad81b9762b9a0e69",
  "MajorDailyReturns/NividiaDailyPrices.csv" =
    "ddb0ffd3de4972ecadd179e1c1672d0a28c434f244b552d7a84e913520bf1e69")
for (name in names(expected_sha256)) {
  path <- file.path(upstream, name)
  found <- system2("sha256sum", shQuote(path), stdout = TRUE)
  if (sub(" .*", "", found) != expected_sha256[[name]]) {
    stop("SHA-256 mismatch for ", name, "; check out the pinned commit")
  }
}

notebook <- fromJSON(file.path(upstream, "VolatilityExperiment.ipynb"),
                     simplifyVector = FALSE)
cell_source <- function(i) paste(unlist(notebook$cells[[i]]$source), collapse = "")
authors <- new.env()
eval(parse(text = cell_source(2)), envir = authors)  # score and beta functions
preparation <- strsplit(cell_source(3), "### Compute all conformity scores",
                        fixed = TRUE)[[1]][1]
owd <- setwd(upstream)
eval(parse(text = preparation), envir = authors)      # prices and returns
setwd(owd)

lookback <- 1250
stocks <- list(
  "AMD"        = list(returns = authors$returnsAMD,        prices = authors$amd),
  "Blackberry" = list(returns = authors$returnsBlackberry, prices = authors$blackberry),
  "Fannie Mae" = list(returns = authors$returnsFannie,     prices = authors$fannie),
  "Nvidia"     = list(returns = authors$returnsNividia,    prices = authors$nividia))

fit_one <- function(name) {
  started <- Sys.time()
  returns <- stocks[[name]]$returns
  fitted <- authors$garchConformalForcastingComputeScores(returns, lookback = lookback)
  variance <- fitted[[2]]
  first <- max(100, lookback)
  target <- returns[first:length(returns)]
  unnormalized <- abs(target^2 - variance)
  stopifnot(length(variance) == length(target),
            all(is.finite(variance)), all(variance > 0),
            isTRUE(all.equal(fitted[[1]], unnormalized / variance, tolerance = 1e-12)))
  message(sprintf("%s: %d forecasts in %.1f min", name, length(variance),
                  as.numeric(difftime(Sys.time(), started, units = "mins"))))
  list(normalized = list(scores = fitted[[1]], one_step_ahead_variance = variance),
       unnormalized = list(scores = unnormalized, one_step_ahead_variance = variance))
}

cores <- as.integer(Sys.getenv("DTACI_CORES", detectCores()))
# Interleave long and short series so that two workers finish together.
order <- c("AMD", "Fannie Mae", "Blackberry", "Nvidia")
fits <- mclapply(order, fit_one, mc.cores = cores, mc.preschedule = FALSE)
failed <- vapply(fits, inherits, logical(1), "try-error")
if (any(failed)) stop("GARCH fitting failed for: ", paste(order[failed], collapse = ", "))
names(fits) <- order
fits <- fits[names(stocks)]

checkpoint <- list(
  scores_and_forecasts = fits,
  return_series = lapply(stocks, `[[`, "returns"),
  raw_dates_descending = lapply(stocks, function(s) s$prices$Date),
  lookback = lookback,
  provenance = list(
    upstream_commit = "1288af7929c7d5c741735f4194272e9b3d9ffb39",
    r_version = R.version.string,
    rugarch_version = as.character(packageVersion("rugarch")),
    created = format(Sys.time(), tz = "UTC", usetz = TRUE)))
saveRDS(checkpoint, output)
message("Wrote ", output)
