# Hold for the last shot, or shoot early? R / tidyverse implementation.
#
# Independent implementation of python/13_hold_decision.py, written from the
# rules in docs/design.md (pre-specified November 28, 2026), reading the same
# committed inputs: data/possessions/<league>_<season>.parquet and
# data/raw_pbp/*.parquet. python/04_reconcile.py --hold compares the two:
# counts and point estimates to 1e-9, interval endpoints within 10% of the
# Python interval's width (the two languages draw different resamples).
#
# Outputs: <season out>/hold_possessions_r.csv
#          output/hold_decision_counts_r.csv
#          output/hold_decision_cells_r.csv
#          output/hold_decision_estimates_r.csv
#
# Run: Rscript R/13_hold_decision.R

suppressPackageStartupMessages({
  library(nanoparquet)
  library(dplyr)
  library(tidyr)
  library(stringr)
  library(purrr)
  library(readr)
})

ROOT <- normalizePath(file.path(dirname(sub("^--file=", "", grep("^--file=", commandArgs(), value = TRUE)[1])), ".."))
if (is.na(ROOT) || !dir.exists(ROOT)) ROOT <- normalizePath(".")
source(file.path(ROOT, "R", "functions.R"))

SEASONS <- tribble(
  ~league, ~season,
  "nba", "2023-24", "nba", "2024-25", "nba", "2025-26",
  "wnba", "2024", "wnba", "2025", "wnba", "2026"
)
START_LO <- 25; START_HI <- 38
HOLD_END <- 5; EARLY_END <- 20; EARLY_WITHIN <- 8
MIN_ARM <- 10
REPS <- 4000
SEEDS <- c("nba 2023-24" = 2301, "nba 2024-25" = 2302, "nba 2025-26" = 2303,
           "wnba 2024" = 2304, "wnba 2025" = 2305, "wnba 2026" = 2306,
           "nba pooled" = 2311, "wnba pooled" = 2312)
# Post hoc check, added November 29, 2026 after the pooled NBA estimate was
# known (not in docs/design.md): the pooled NBA stratified estimate without
# the dead-ball 25-27 s cell, where only 5, 10, and 12 possessions shot early
# by season. Same cells, weights, and bootstrap otherwise.
POST_HOC_DROP <- c("25-27", "dead")
POST_HOC_NAME <- "stratified_post_hoc_without_dead_25_27"

season_dir <- function(league, season) {
  if (league == "nba" && season == "2023-24") file.path(ROOT, "output")
  else file.path(ROOT, "output", "seasons", paste0(league, "_", season))
}

start_band <- function(s) {
  case_when(s <= 27 ~ "25-27", s <= 30 ~ "28-30", s <= 33 ~ "31-33", TRUE ~ "34-38")
}

# Q1-Q3 events in game-clock order with the study's running-score rules.
read_events <- function(league, season) {
  files <- sort(list.files(file.path(ROOT, "data", "raw_pbp"),
                           pattern = paste0("^", season_prefix(league, season), ".*\\.parquet$"),
                           full.names = TRUE))
  map_dfr(files, function(f) {
    read_parquet(f) %>%
      select(gameId, actionNumber, clock, period, actionType, description,
             teamId, location, scoreHome, scoreAway)
  }) %>%
    mutate(
      game_id = as.numeric(gameId),
      period = as.integer(period),
      action_num = as.integer(actionNumber),
      secs_left = parse_clock_secs(clock),
      team_id = suppressWarnings(as.numeric(teamId)),
      scoring = trimws(actionType) %in% c("Made Shot", "Free Throw"),
      score_h = suppressWarnings(as.numeric(if_else(scoring & location == "h" & scoreHome != "",
                                                    scoreHome, NA_character_))),
      score_a = suppressWarnings(as.numeric(if_else(scoring & location == "v" & scoreAway != "",
                                                    scoreAway, NA_character_)))
    ) %>%
    arrange(game_id, period, desc(secs_left), action_num) %>%
    group_by(game_id) %>%
    mutate(score_h = cummax(replace_na(score_h, 0)),
           score_a = cummax(replace_na(score_a, 0))) %>%
    ungroup() %>%
    filter(!is.na(secs_left), period %in% 1:3)
}

hold_possessions <- function(league, season) {
  poss <- read_parquet(file.path(ROOT, "data", "possessions",
                                 paste0(league, "_", season, ".parquet"))) %>%
    as_tibble() %>%
    filter(PERIOD %in% 1:3, start_secs >= START_LO, start_secs <= START_HI) %>%
    transmute(game_id = as.numeric(game_id), period = as.integer(PERIOD), start_secs, end_secs,
              team_id = as.numeric(offense_team_id))
  ev <- read_events(league, season)

  sides <- ev %>%
    filter(location %in% c("h", "v"), !is.na(team_id), team_id > 0) %>%
    distinct(game_id, team_id, location)
  live_starts <- ev %>%
    filter(actionType == "Rebound" | str_detect(description, "STEAL")) %>%
    transmute(game_id, period, team_id, start_secs = floor(secs_left)) %>%
    distinct() %>%
    mutate(live = TRUE)
  score_start <- poss %>%
    distinct(game_id, period, start_secs) %>%
    inner_join(ev %>% select(game_id, period, secs_left, action_num, score_h, score_a),
               by = c("game_id", "period"), relationship = "many-to-many") %>%
    filter(secs_left >= start_secs) %>%
    arrange(game_id, period, start_secs, desc(secs_left), action_num) %>%
    group_by(game_id, period, start_secs) %>%
    summarise(h0 = last(score_h), a0 = last(score_a), .groups = "drop")
  score_end <- ev %>%
    group_by(game_id, period) %>%
    summarise(h1 = last(score_h), a1 = last(score_a), .groups = "drop")

  out <- poss %>%
    left_join(sides, by = c("game_id", "team_id")) %>%
    left_join(live_starts, by = c("game_id", "period", "team_id", "start_secs")) %>%
    left_join(score_start, by = c("game_id", "period", "start_secs")) %>%
    left_join(score_end, by = c("game_id", "period")) %>%
    mutate(
      start_type = if_else(coalesce(live, FALSE), "live", "dead"),
      band = start_band(start_secs),
      home_net = (h1 - h0) - (a1 - a0),
      net = if_else(location == "h", home_net, -home_net),
      arm = case_when(end_secs <= HOLD_END ~ "hold", end_secs >= EARLY_END ~ "early",
                      TRUE ~ "neither"),
      arm_alt = case_when(end_secs <= HOLD_END ~ "hold",
                          start_secs - end_secs <= EARLY_WITHIN ~ "early",
                          TRUE ~ "neither")
    ) %>%
    select(game_id, period, team_id, location, start_secs, end_secs, band, start_type,
           arm, arm_alt, net) %>%
    arrange(game_id, period, desc(start_secs), team_id, desc(end_secs))
  stopifnot(!anyNA(out$location), !anyNA(out$net))
  out
}

cell_summary <- function(frame, arm_col) {
  frame %>%
    mutate(a = .data[[arm_col]]) %>%
    group_by(band, start_type) %>%
    summarise(n_early = sum(a == "early"), n_hold = sum(a == "hold"),
              n_neither = sum(a == "neither"),
              mean_net_early = if (any(a == "early")) mean(net[a == "early"]) else NA_real_,
              mean_net_hold = if (any(a == "hold")) mean(net[a == "hold"]) else NA_real_,
              .groups = "drop") %>%
    arrange(band, start_type)
}

# Game-clustered bootstrap of the raw and stratified shoot-early minus hold.
# Each game becomes one row of sums and counts per (cell, arm); a resample
# draws games with replacement and recombines those rows.
# With drop_cell = c(band, start_type), that cell is also left out of the
# stratified estimate and only the stratified row is returned (post hoc check).
hold_estimates <- function(frame, arm_col, seed, drop_cell = NULL) {
  cells <- cell_summary(frame, arm_col)
  kept <- cells %>% filter(n_early >= MIN_ARM, n_hold >= MIN_ARM)
  if (!is.null(drop_cell)) {
    kept <- kept %>% filter(!(band == drop_cell[1] & start_type == drop_cell[2]))
  }
  kept <- kept %>%
    mutate(cell = paste(band, start_type, sep = "|"), w = n_hold / sum(n_hold))
  f <- frame %>%
    mutate(a = .data[[arm_col]], cell = paste(band, start_type, sep = "|")) %>%
    filter(a %in% c("early", "hold"))
  games <- sort(unique(f$game_id))

  # one column per (cell or "raw") x arm x (sum, n)
  long <- bind_rows(f %>% mutate(cell = "raw"), f %>% filter(cell %in% kept$cell)) %>%
    group_by(game_id, cell, a) %>%
    summarise(s = sum(net), n = n(), .groups = "drop") %>%
    pivot_wider(names_from = c(cell, a), values_from = c(s, n), values_fill = 0)
  m <- as.matrix(long[match(games, long$game_id), setdiff(names(long), "game_id")])

  estimate_from <- function(tot) {
    pick <- function(stat, cell, arm) tot[[paste0(stat, "_", cell, "_", arm)]]
    diff_in <- function(cell) {
      pick("s", cell, "early") / pick("n", cell, "early") -
        pick("s", cell, "hold") / pick("n", cell, "hold")
    }
    empty <- any(map_lgl(kept$cell, function(k) {
      pick("n", k, "early") == 0 || pick("n", k, "hold") == 0
    }))
    c(raw = diff_in("raw"),
      stratified = if (empty) NA_real_ else sum(kept$w * map_dbl(kept$cell, diff_in)))
  }
  full <- estimate_from(as.list(colSums(m)))

  set.seed(seed)
  boots <- map(seq_len(REPS), function(i) {
    draws <- tabulate(sample.int(length(games), length(games), replace = TRUE),
                      nbins = length(games))
    estimate_from(as.list(drop(crossprod(draws, m))))
  }) %>% do.call(rbind, .)
  strat_ok <- !is.na(boots[, "stratified"])

  base <- tibble(reps = REPS, n_early = sum(f$a == "early"), n_hold = sum(f$a == "hold"),
                 games = length(games))
  out <- bind_rows(
    tibble(estimator = "raw", estimate = full[["raw"]],
           ci_lo = quantile(boots[, "raw"], 0.025, names = FALSE, type = 7),
           ci_hi = quantile(boots[, "raw"], 0.975, names = FALSE, type = 7)) %>%
      bind_cols(base) %>%
      mutate(cells_kept = NA_integer_, holds_dropped = 0L, reps_dropped = 0L),
    tibble(estimator = "stratified", estimate = full[["stratified"]],
           ci_lo = quantile(boots[strat_ok, "stratified"], 0.025, names = FALSE, type = 7),
           ci_hi = quantile(boots[strat_ok, "stratified"], 0.975, names = FALSE, type = 7)) %>%
      bind_cols(base) %>%
      mutate(cells_kept = nrow(kept),
             holds_dropped = as.integer(sum(cells$n_hold) - sum(kept$n_hold)),
             reps_dropped = as.integer(sum(!strat_ok)))
  )
  if (is.null(drop_cell)) return(out)
  out %>% filter(estimator == "stratified") %>% mutate(estimator = POST_HOC_NAME)
}

per_season <- pmap(SEASONS, function(league, season) {
  frame <- hold_possessions(league, season)
  write_csv(frame, file.path(season_dir(league, season), "hold_possessions_r.csv"))
  message(sprintf("%s %s: %s possessions starting at %d-%ds", toupper(league), season,
                  format(nrow(frame), big.mark = ","), START_LO, START_HI))
  frame %>% mutate(league = league, season = season)
})
all_poss <- bind_rows(per_season)

groups <- c(
  map(per_season, function(f) list(league = f$league[1], season = f$season[1], frame = f)),
  map(c("nba", "wnba"), function(lg) {
    list(league = lg, season = "pooled", frame = all_poss %>% filter(league == lg))
  })
)

counts <- map_dfr(groups, function(g) {
  f <- g$frame
  tibble(league = g$league, season = g$season, possessions = nrow(f),
         early = sum(f$arm == "early"), hold = sum(f$arm == "hold"),
         neither = sum(f$arm == "neither"), early_alt = sum(f$arm_alt == "early"),
         live_share = mean(f$start_type == "live"), hold_share = mean(f$arm == "hold"))
})
cells <- map_dfr(groups, function(g) {
  cell_summary(g$frame, "arm") %>%
    mutate(league = g$league, season = g$season, .before = 1)
})
estimates <- map_dfr(groups, function(g) {
  seed <- SEEDS[[paste(g$league, g$season)]]
  bind_rows(
    hold_estimates(g$frame, "arm", seed) %>% mutate(rule = "primary"),
    hold_estimates(g$frame, "arm_alt", seed + 100) %>% mutate(rule = "within_8s"),
    if (g$league == "nba" && g$season == "pooled") {
      hold_estimates(g$frame, "arm", seed + 200, drop_cell = POST_HOC_DROP) %>%
        mutate(rule = "primary")
    }
  ) %>% mutate(league = g$league, season = g$season, .before = 1)
}) %>% relocate(rule, .after = season)

write_csv(counts, file.path(ROOT, "output", "hold_decision_counts_r.csv"))
write_csv(cells, file.path(ROOT, "output", "hold_decision_cells_r.csv"))
write_csv(estimates, file.path(ROOT, "output", "hold_decision_estimates_r.csv"))
print(as.data.frame(estimates %>% select(league, season, rule, estimator, estimate, ci_lo, ci_hi)))
