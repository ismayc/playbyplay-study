# Review checks of November 28, 2026 (PB-2, PB-3, PB-6), R / tidyverse side.
#
# Independent implementation of python/14_sensitivity.py: reads the raw
# events itself (data/raw_pbp) and the R pipeline's own window tables
# (team_period_windows_r.csv from R/02_analysis.R). python/04_reconcile.py
# --sensitivity compares the two: counts and point estimates to 1e-9,
# interval endpoints within 10% of the Python interval's width.
#
#   1. eFG of window FGAs with 28-35.99 s left minus 36-59.99 s left
#   2. restricted net gap under other first-shot windows and placebo splits
#   3. the published comparison without heave periods (FGA >= 35 ft, <= 3 s)
#   4. the opponent's personal fouls in the window, by arm
#   5. a chi-square test that every team shares one 2-for-1 rate (added
#      November 29, 2026, post hoc), from team_2for1_r.csv
# Intervals: game-clustered bootstrap, 4,000 resamples.
#
# Outputs: output/efg_cost_r.csv, output/window_sensitivity_r.csv,
#          output/fouls_to_give_r.csv, output/team_rate_test_r.csv
# Run: Rscript R/14_sensitivity.R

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

REPS <- 4000
SEASONS <- tribble(
  ~league, ~season,
  "nba", "2023-24", "nba", "2024-25", "nba", "2025-26",
  "wnba", "2024", "wnba", "2025", "wnba", "2026"
)
GROUPS <- list("nba 2023-24" = "nba 2023-24",
               "nba pooled" = c("nba 2023-24", "nba 2024-25", "nba 2025-26"),
               "wnba pooled" = c("wnba 2024", "wnba 2025", "wnba 2026"))
# label, treated [lo, hi), control [lo, hi); a top of 45 is inclusive
WINDOWS <- tribble(
  ~spec, ~t_lo, ~t_hi, ~c_lo, ~c_hi,
  "published 32-45 vs 20-32", 32, 45, 20, 32,
  "donut 32-45 vs 20-28", 32, 45, 20, 28,
  "placebo 36-45 vs 32-36", 36, 45, 32, 36,
  "placebo 40-45 vs 32-40", 40, 45, 32, 40,
  "tighter 32-40 vs 24-32", 32, 40, 24, 32,
  "tighter 32-38 vs 26-32", 32, 38, 26, 32,
  "tighter 32-36 vs 28-32", 32, 36, 28, 32
)

season_dir <- function(league, season) {
  if (league == "nba" && season == "2023-24") file.path(ROOT, "output")
  else file.path(ROOT, "output", "seasons", paste0(league, "_", season))
}
in_range <- function(x, lo, hi) x >= lo & (if (hi == 45) x <= hi else x < hi)

# Difference of two ratio means, resampling games with replacement.
cluster_boot <- function(game, a_sum, a_n, b_sum, b_n, seed) {
  per_game <- tibble(game, a_sum, a_n, b_sum, b_n) %>%
    group_by(game) %>%
    summarise(across(everything(), sum), .groups = "drop")
  m <- as.matrix(per_game[, c("a_sum", "a_n", "b_sum", "b_n")])
  ratio_diff <- function(t) t[1] / t[2] - t[3] / t[4]
  set.seed(seed)
  boots <- map_dbl(seq_len(REPS), function(i) {
    w <- tabulate(sample.int(nrow(m), nrow(m), replace = TRUE), nbins = nrow(m))
    ratio_diff(drop(crossprod(w, m)))
  })
  tibble(estimate = ratio_diff(colSums(m)),
         ci_lo = quantile(boots, 0.025, names = FALSE),
         ci_hi = quantile(boots, 0.975, names = FALSE))
}

window_events <- function(league, season) {
  files <- sort(list.files(file.path(ROOT, "data", "raw_pbp"),
                           pattern = paste0("^", season_prefix(league, season), ".*\\.parquet$"),
                           full.names = TRUE))
  map_dfr(files, function(f) {
    read_parquet(f) %>%
      select(gameId, clock, period, actionType, subType, location, isFieldGoal,
             shotResult, shotValue, shotDistance)
  }) %>%
    mutate(game_id = as.numeric(gameId), period = as.integer(period),
           secs_left = parse_clock_secs(clock)) %>%
    filter(period %in% 1:3, !is.na(secs_left), secs_left <= 60)
}

events <- pmap(SEASONS, function(league, season) {
  message("reading ", league, " ", season)
  window_events(league, season)
}) %>% set_names(paste(SEASONS$league, SEASONS$season))
windows <- pmap(SEASONS, function(league, season) {
  read_csv(file.path(season_dir(league, season), "team_period_windows_r.csv"),
           show_col_types = FALSE) %>%
    mutate(game_id = as.numeric(gameId))
}) %>% set_names(paste(SEASONS$league, SEASONS$season))

efg_rows <- list(); win_rows <- list(); foul_rows <- list()
for (gi in seq_along(GROUPS)) {
  name <- names(GROUPS)[gi]
  ev <- bind_rows(events[GROUPS[[gi]]])
  win <- bind_rows(windows[GROUPS[[gi]]])

  # 1. shot-quality cost
  shots <- ev %>%
    filter(isFieldGoal == "1") %>%
    mutate(made = shotResult == "Made",
           pts = made + 0.5 * (made & suppressWarnings(as.numeric(shotValue)) == 3),
           late = in_range(secs_left, 28, 36), early = in_range(secs_left, 36, 60)) %>%
    filter(late | early)
  b <- cluster_boot(shots$game_id, if_else(shots$late, shots$pts, 0), as.numeric(shots$late),
                    if_else(!shots$late, shots$pts, 0), as.numeric(!shots$late), seed = 2401 + gi)
  efg_rows[[gi]] <- tibble(group = name,
                           efg_28_35 = mean(shots$pts[shots$late]), n_28_35 = sum(shots$late),
                           efg_36_59 = mean(shots$pts[!shots$late]), n_36_59 = sum(!shots$late)) %>%
    bind_cols(b %>% rename(diff = estimate)) %>%
    mutate(points_per_shot_diff = 2 * diff, pps_ci_lo = 2 * ci_lo, pps_ci_hi = 2 * ci_hi,
           reps = REPS)

  # 2 and 3. window sensitivity and heave exclusion
  heave <- ev %>%
    filter(isFieldGoal == "1", secs_left <= 3,
           suppressWarnings(as.numeric(shotDistance)) >= 35) %>%
    distinct(game_id, period) %>%
    mutate(heave = TRUE)
  win <- win %>%
    left_join(heave, by = c("game_id", "period")) %>%
    mutate(heave = coalesce(heave, FALSE))
  specs <- bind_rows(WINDOWS %>% mutate(drop_heave = FALSE),
                     WINDOWS[1, ] %>% mutate(spec = "published, heave periods dropped",
                                             drop_heave = TRUE))
  win_rows[[gi]] <- pmap_dfr(specs, function(spec, t_lo, t_hi, c_lo, c_hi, drop_heave) {
    w <- if (drop_heave) filter(win, !heave) else win
    ta <- in_range(w$first_fga_sec, t_lo, t_hi)
    cb <- in_range(w$first_fga_sec, c_lo, c_hi)
    cluster_boot(w$game_id, if_else(ta, w$net, 0), as.numeric(ta),
                 if_else(cb, w$net, 0), as.numeric(cb),
                 seed = 2410 + 20 * gi + match(spec, specs$spec)) %>%
      mutate(group = name, spec = spec, .before = 1) %>%
      mutate(n_treated = sum(ta), n_control = sum(cb), reps = REPS)
  })

  # 4. fouls to give: personal fouls by the opponent, credited to the team
  fouls <- ev %>%
    filter(actionType == "Foul", subType == "Personal", location %in% c("h", "v")) %>%
    mutate(location = if_else(location == "h", "v", "h")) %>%
    count(game_id, period, location, name = "opp_fouls")
  foul_rows[[gi]] <- win %>%
    left_join(fouls, by = c("game_id", "period", "location")) %>%
    mutate(opp_fouls = replace_na(opp_fouls, 0L),
           arm = if_else(two_for_one, "first shot 32+ s", "first shot under 32 s")) %>%
    group_by(arm) %>%
    summarise(team_periods = n(), mean_opp_personal_fouls = mean(opp_fouls),
              share_with_any = mean(opp_fouls > 0), .groups = "drop") %>%
    mutate(group = name, .before = 1)
}

write_csv(bind_rows(efg_rows), file.path(ROOT, "output", "efg_cost_r.csv"))
write_csv(bind_rows(win_rows), file.path(ROOT, "output", "window_sensitivity_r.csv"))
write_csv(bind_rows(foul_rows), file.path(ROOT, "output", "fouls_to_give_r.csv"))

# 5. team rates: Pearson chi-square test that every team shares one 2-for-1
# rate, NBA 2023-24, from the R pipeline's own team table
team <- read_csv(file.path(ROOT, "output", "team_2for1_r.csv"), show_col_types = FALSE)
test <- suppressWarnings(chisq.test(cbind(team$tfo, team$windows - team$tfo), correct = FALSE))
team_test <- tibble(group = "nba 2023-24", teams = nrow(team), windows = sum(team$windows),
                    mean_windows = mean(team$windows),
                    league_rate = sum(team$tfo) / sum(team$windows),
                    rate_max = max(team$rate), rate_min = min(team$rate),
                    rate_range = max(team$rate) - min(team$rate),
                    chi_square = unname(test$statistic), df = unname(test$parameter),
                    p_value = test$p.value)
write_csv(team_test, file.path(ROOT, "output", "team_rate_test_r.csv"))
print(as.data.frame(team_test))
print(as.data.frame(bind_rows(efg_rows)))
print(as.data.frame(bind_rows(win_rows)))
