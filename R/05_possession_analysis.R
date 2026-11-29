# The decision-team design, R / tidyverse implementation (built possessions).
#
# Independent implementation of python/05_possession_analysis.py --source
# built, written from its definitions and reading the same committed inputs:
# data/possessions/<league>_<season>.parquet (pbpstats library) and
# data/raw_pbp/*.parquet (V3 events, for scores, sides, and tricodes).
#
#   The team whose possession is live at the 40-second mark of Q1-Q3
#   (start >= 40, end < 40) is the decision team. Its possession is
#     quick       ends with 28 s or more left
#     normal      ends with 16-27 s left
#     full_clock  ends with 15 s or less left (called "hold" until
#                 2026-11-28; it is not a hold for the last shot, see
#                 docs/design.md)
#   Outcome: net points from the 40-second mark to the end of the period.
#
# The archive source (python/05 --source archive) is not repeated here; it is
# checked against the built source by python/08_reconcile_possessions.py.
#
# Outputs (per league-season, in <season out>/built/):
#   decision_windows_r.csv, decision_summary_r.csv,
#   bootstrap_decision_quick_vs_full_clock_r.csv, proxy_vs_possession_r.csv
# python/04_reconcile.py --decision compares them with the Python files.
#
# Run: Rscript R/05_possession_analysis.R            every league-season

suppressPackageStartupMessages({
  library(nanoparquet)
  library(dplyr)
  library(tidyr)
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
DECISION_T <- 40
QUICK_END <- 28
FULL_CLOCK_END <- 15
REPS <- 4000

season_dir <- function(league, season) {
  if (league == "nba" && season == "2023-24") file.path(ROOT, "output")
  else file.path(ROOT, "output", "seasons", paste0(league, "_", season))
}

decision_analysis <- function(league, season, seed) {
  files <- sort(list.files(file.path(ROOT, "data", "raw_pbp"),
                           pattern = paste0("^", season_prefix(league, season), ".*\\.parquet$"),
                           full.names = TRUE))
  ev <- map_dfr(files, function(f) {
    read_parquet(f) %>%
      select(gameId, actionNumber, clock, period, actionType, teamId, teamTricode,
             location, scoreHome, scoreAway)
  }) %>%
    mutate(game_id = as.numeric(gameId), period = as.integer(period),
           action_num = as.integer(actionNumber), secs_left = parse_clock_secs(clock),
           scoring = trimws(actionType) %in% c("Made Shot", "Free Throw"),
           score_h = suppressWarnings(as.numeric(if_else(
             scoring & location == "h" & scoreHome != "", scoreHome, NA_character_))),
           score_a = suppressWarnings(as.numeric(if_else(
             scoring & location == "v" & scoreAway != "", scoreAway, NA_character_))))

  tricodes <- ev %>%
    filter(teamTricode != "") %>%
    distinct(game_id, team_id = suppressWarnings(as.numeric(teamId)), offense = teamTricode)
  sides <- ev %>%
    filter(location %in% c("h", "v"), teamTricode != "") %>%
    distinct(game_id, offense = teamTricode, location)

  scored <- ev %>%
    arrange(game_id, period, desc(secs_left), action_num) %>%
    group_by(game_id) %>%
    mutate(score_h = cummax(replace_na(score_h, 0)), score_a = cummax(replace_na(score_a, 0))) %>%
    ungroup() %>%
    filter(!is.na(secs_left), period %in% 1:3)
  marks <- scored %>%
    group_by(game_id, period) %>%
    summarise(h0 = last(score_h[secs_left > DECISION_T]), a0 = last(score_a[secs_left > DECISION_T]),
              h1 = last(score_h), a1 = last(score_a), .groups = "drop") %>%
    filter(!is.na(h0)) %>%
    mutate(h_net = (h1 - h0) - (a1 - a0))

  poss <- read_parquet(file.path(ROOT, "data", "possessions",
                                 paste0(league, "_", season, ".parquet"))) %>%
    as_tibble() %>%
    mutate(game_id = as.numeric(game_id), team_id = as.numeric(offense_team_id),
           period = as.integer(PERIOD), used = FGA > 0 | FTA > 0 | TURNOVERS > 0) %>%
    left_join(tricodes, by = c("game_id", "team_id"))
  stopifnot(!anyNA(poss$offense))

  decision <- poss %>%
    filter(period %in% 1:3, start_secs >= DECISION_T, end_secs < DECISION_T) %>%
    add_count(game_id, period, name = "n_at_mark") %>%
    filter(n_at_mark == 1) %>%
    mutate(behavior = case_when(end_secs >= QUICK_END ~ "quick",
                                end_secs <= FULL_CLOCK_END ~ "full_clock",
                                TRUE ~ "normal"))
  later <- poss %>%
    filter(period %in% 1:3, start_secs < DECISION_T, used) %>%
    count(game_id, period, offense, name = "n_later_poss")

  merged <- decision %>%
    left_join(later, by = c("game_id", "period", "offense")) %>%
    mutate(n_later_poss = replace_na(n_later_poss, 0L)) %>%
    inner_join(sides, by = c("game_id", "offense")) %>%
    inner_join(marks, by = c("game_id", "period")) %>%
    mutate(net = if_else(location == "h", h_net, -h_net)) %>%
    arrange(game_id, period)

  windows <- merged %>%
    transmute(game_id, PERIOD = period, offense, behavior, start_secs, end_secs,
              n_later_poss, net)
  summary_tbl <- merged %>%
    group_by(behavior) %>%
    summarise(n = n(), mean_net = mean(net), mean_later_poss = mean(n_later_poss),
              mean_release = mean(end_secs), to_share = mean(TURNOVERS > 0), .groups = "drop") %>%
    arrange(desc(mean_release))

  boot_frame <- merged %>%
    filter(behavior %in% c("quick", "full_clock")) %>%
    mutate(two_for_one = behavior == "quick")
  boot <- boot_diff(boot_frame, "net", seed = seed, reps = REPS) %>%
    mutate(quantity = "decision_quick_minus_full_clock_net", .before = 1)

  w <- read_csv(file.path(season_dir(league, season), "team_period_windows_r.csv"),
                show_col_types = FALSE) %>%
    mutate(game_id = as.numeric(gameId))
  pv <- merged %>% inner_join(w, by = c("game_id", "period", "location"))
  proxy <- tibble(
    quantity = "proxy_vs_observed_choice",
    quick_correctly_flagged = mean(pv$two_for_one[pv$behavior == "quick"]),
    full_clock_correctly_unflagged = mean(!pv$two_for_one[pv$behavior == "full_clock"]),
    n_quick = sum(pv$behavior == "quick"),
    n_full_clock = sum(pv$behavior == "full_clock")
  )

  out <- file.path(season_dir(league, season), "built")
  write_csv(windows, file.path(out, "decision_windows_r.csv"))
  write_csv(summary_tbl, file.path(out, "decision_summary_r.csv"))
  write_csv(boot, file.path(out, "bootstrap_decision_quick_vs_full_clock_r.csv"))
  write_csv(proxy, file.path(out, "proxy_vs_possession_r.csv"))
  message(sprintf("%s %s: %d decision periods; quick minus full clock %+.3f [%+.3f, %+.3f]",
                  toupper(league), season, nrow(windows), boot$estimate, boot$ci_lo, boot$ci_hi))
  invisible(windows)
}

seeds <- c(521, 522, 523, 524, 525, 526)
pwalk(list(SEASONS$league, SEASONS$season, seeds), decision_analysis)
