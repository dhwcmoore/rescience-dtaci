# Run from the dtaci-replication project root: Rscript dtaci-followup-audit.R
source("DtACI.R")
source("MVP.R")
source("AgACI.R")

base <- "ReplicationAnalysis-20261204-0956"
ext <- "Extension-SP500-2018-2025"
x <- readRDS(file.path(base, "rolling_scores_forecasts.rds"))
saved <- read.csv(file.path(base, "daily_outcomes.csv"))
sp <- read.csv(file.path(ext, "sp500-daily-intervals.csv"))
gammas <- c(.001, .002, .004, .008, .016, .032, .064, .128)
seeds <- 2026:2030
output <- "FourStockDirectAudit"
if (file.exists(output)) stop("Output already exists: ", output)

find_beta <- function(past, current) {
  lo <- 0
  hi <- 1
  while (hi - lo > .001) {
    mid <- (lo + hi) / 2
    if (quantile(past, 1 - mid, names = FALSE) > current) lo <- mid else hi <- mid
  }
  (lo + hi) / 2
}

intervals <- function(level, error, target, dates, variance, actual,
                      past, normalized, stock, score_type, method, seed) {
  stopifnot(length(level) == length(target), all(is.finite(level)))
  kind <- ifelse(level <= 0, "unbounded", ifelse(level >= 1, "empty", "bounded"))
  finite <- which(kind == "bounded")
  unbounded <- kind == "unbounded"
  radius <- vapply(finite, function(j) {
    quantile(past(target[j]), 1 - level[j], names = FALSE)
  }, numeric(1))
  centre <- variance[target[finite]]
  if (normalized) radius <- radius * centre
  lower <- upper <- width <- rep(NA_real_, length(target))
  lower[finite] <- pmax(0, centre - radius)
  upper[finite] <- centre + radius
  width[finite] <- upper[finite] - lower[finite]
  lower[unbounded] <- 0
  upper[unbounded] <- Inf
  hit <- unbounded
  hit[finite] <- actual[target[finite]] >= lower[finite] &
                 actual[target[finite]] <= upper[finite]
  stopifnot(all(is.finite(width[finite])), all(width[finite] >= 0))
  data.frame(stock, date = dates, score = score_type, method, seed,
             variance = variance[target], actual = actual[target], level, kind,
             lower, upper, width, direct_hit = hit, notebook_hit = error == 0)
}

rows <- list()
for (stock in names(x$scores_and_forecasts)) {
  dates_desc <- x$raw_dates_descending[[stock]]
  raw_dates <- rev(as.Date(dates_desc, "%m/%d/%y"))
  pair <- x$scores_and_forecasts[[stock]]
  stopifnot(identical(as.numeric(pair$normalized$one_step_ahead_variance),
                      as.numeric(pair$unnormalized$one_step_ahead_variance)))
  for (score_type in c("normalized", "unnormalized")) {
    s <- pair[[score_type]]
    scores <- s$scores
    v <- s$one_step_ahead_variance
    actual <- tail(x$return_series[[stock]], length(scores))^2
    normalized <- score_type == "normalized"
    score_check <- abs(actual - v)
    if (normalized) score_check <- score_check / v
    stopifnot(all(is.finite(scores)), all(is.finite(v)), all(v > 0),
              isTRUE(all.equal(as.numeric(score_check), as.numeric(scores))))
    target <- seq.int(2L, length(scores))
    dates <- tail(raw_dates, length(target))
    past <- function(i) scores[seq.int(max(1L, i - x$lookback), i - 1L)]
    beta <- vapply(target, function(i) find_beta(past(i), scores[i]), numeric(1))
    set.seed(2026)
    dt <- conformalAdaptStable(beta, .1, gammas, sigma = .001, eta = 2.72)
    ag <- agaci(beta, .1, gammas)
    record <- function(level, error, method, seed = 0L) {
      d <- intervals(level, error, target, dates, v, actual, past,
                     normalized, stock, score_type, method, seed)
      if (seed == 0L) {
        old <- saved[saved$stock == stock & saved$score_type == score_type &
                       saved$method == method, ]
        old <- old[order(old$trading_date), ]
        stopifnot(identical(as.character(d$date), old$trading_date),
                  all(d$notebook_hit == (old$hit_miss == "hit")))
      }
      rows[[length(rows) + 1L]] <<- d
    }
    record(dt[[5]], dt[[6]], "DtACI")
    record(ag[[1]], ag[[2]], "AgACI")
    record(rep(.1, length(beta)), dt[[3]], "Constant Baseline")
    for (seed in seeds) {
      set.seed(seed)
      mvp <- MVP(1 - beta, .1, Keps = 2.12)
      record(1 - mvp[[1]], mvp[[2]], "MVP", seed)
    }
    cat("Reconstructed", stock, score_type, "\n")
  }
}

daily <- do.call(rbind, rows)
stopifnot(nrow(daily) == 21201L * 2L * (3L + length(seeds)),
          !anyDuplicated(daily[c("stock", "date", "score", "method", "seed")]))
groups <- split(daily, list(daily$stock, daily$method, daily$seed), drop = TRUE)
paired <- do.call(rbind, lapply(groups, function(g) {
  a <- g[g$score == "normalized", ]
  b <- g[g$score == "unnormalized", ]
  stopifnot(identical(a$date, b$date))
  both <- a$kind == "bounded" & b$kind == "bounded"
  data.frame(stock = a$stock[1], method = a$method[1], seed = a$seed[1],
             days = sum(both), normalized_hits = sum(a$direct_hit[both]),
             unnormalized_hits = sum(b$direct_hit[both]),
             normalized_narrower = sum(a$width[both] < b$width[both]),
             unnormalized_narrower = sum(b$width[both] < a$width[both]),
             ties = sum(a$width[both] == b$width[both]))
}))

summarize <- function(g) {
  finite <- g$kind == "bounded"
  w <- if ("width" %in% names(g)) g$width else g$bounded_width
  data.frame(days = nrow(g), bounded = sum(finite),
             lower_zero = sum(g$lower[finite] == 0),
             lower_positive = sum(g$lower[finite] > 0),
             unbounded = sum(g$kind == "unbounded"),
             direct_hits = sum(g$direct_hit),
             rule_disagreements = sum(g$direct_hit != g$notebook_hit),
             median_width = median(w[finite]),
             p90_width = unname(quantile(w[finite], .9)),
             median_abs_return_cap = median(sqrt(g$upper[finite])),
             p90_abs_return_cap = unname(quantile(sqrt(g$upper[finite]), .9)))
}

summaries <- function(d) {
  do.call(rbind, lapply(split(d, list(d$stock, d$method, d$score, d$seed),
                             drop = TRUE), function(g) {
    cbind(g[1L, c("stock", "method", "score", "seed")], summarize(g))
  }))
}
sp$stock <- "S&P 500"
sp$seed <- 0L
stopifnot(nrow(sp) == 3040L, !anyDuplicated(sp[c("date", "method", "score")]))
summary <- summaries(rbind(
  daily[c("stock", "method", "score", "seed", "kind", "lower", "upper",
          "width", "direct_hit", "notebook_hit")],
  transform(sp, width = bounded_width)[c(
    "stock", "method", "score", "seed", "kind", "lower", "upper",
    "width", "direct_hit", "notebook_hit")]
))

mvp <- summary[summary$method == "MVP", ]
adaptive <- paired[paired$method %in% c("DtACI", "AgACI"), ]
print(adaptive, row.names = FALSE)
print(aggregate(unbounded ~ score + seed, mvp, sum), row.names = FALSE)
print(summary[summary$method %in% c("DtACI", "AgACI"),
              c("stock", "method", "score", "bounded", "lower_zero",
                "lower_positive", "median_abs_return_cap", "p90_abs_return_cap")],
      row.names = FALSE)

dir.create(output)
write.csv(daily, file.path(output, "daily-direct-intervals.csv"), row.names = FALSE)
write.csv(paired, file.path(output, "jointly-bounded-summary.csv"), row.names = FALSE)
write.csv(summary, file.path(output, "endpoint-and-seed-summary.csv"), row.names = FALSE)
cat("Saved audit files in", normalizePath(output), "\n")
