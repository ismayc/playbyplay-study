# Teams and quarters, R / tidyverse side of python/06_team_quarter.py.
#
# NBA 2023-24 (the published team and quarter tables). Joins the R
# implementation's own window table (team_period_windows_r.csv, from
# R/02_analysis.R) to team identities read from the raw events, then
# summarises by team and by quarter. python/04_reconcile.py --teams compares
# the result with output/team_2for1.csv and output/quarter_2for1.csv to 1e-9.
#
# Outputs: output/team_2for1_r.csv, output/quarter_2for1_r.csv
# Run: Rscript R/06_team_quarter.R

suppressPackageStartupMessages({
  library(nanoparquet)
  library(dplyr)
  library(purrr)
  library(readr)
})

ROOT <- normalizePath(file.path(dirname(sub("^--file=", "", grep("^--file=", commandArgs(), value = TRUE)[1])), ".."))
if (is.na(ROOT) || !dir.exists(ROOT)) ROOT <- normalizePath(".")
source(file.path(ROOT, "R", "functions.R"))

files <- sort(list.files(file.path(ROOT, "data", "raw_pbp"),
                         pattern = paste0("^", season_prefix("nba", "2023-24"), ".*\\.parquet$"),
                         full.names = TRUE))
teams <- map_dfr(files, function(f) {
  read_parquet(f) %>%
    filter(teamTricode != "") %>%
    distinct(gameId, teamTricode, location)
}) %>%
  mutate(gameId = as.numeric(gameId))

windows <- read_csv(file.path(ROOT, "output", "team_period_windows_r.csv"),
                    show_col_types = FALSE) %>%
  mutate(gameId = as.numeric(gameId)) %>%
  left_join(teams, by = c("gameId", "location"))
stopifnot(!anyNA(windows$teamTricode))

team <- windows %>%
  group_by(teamTricode) %>%
  summarise(windows = n(), tfo = sum(two_for_one), rate = mean(two_for_one),
            own_pts = mean(points), net_pts = mean(net), .groups = "drop") %>%
  arrange(desc(rate), teamTricode)
quarter <- windows %>%
  group_by(period) %>%
  summarise(windows = n(), rate = mean(two_for_one),
            own_tfo = mean(points[two_for_one]), own_hold = mean(points[!two_for_one]),
            net_tfo = mean(net[two_for_one]), net_hold = mean(net[!two_for_one]),
            .groups = "drop") %>%
  arrange(period)

write_csv(team, file.path(ROOT, "output", "team_2for1_r.csv"))
write_csv(quarter, file.path(ROOT, "output", "quarter_2for1_r.csv"))
message(sprintf("%d teams; top %s %.3f, bottom %s %.3f", nrow(team),
                team$teamTricode[1], team$rate[1],
                team$teamTricode[nrow(team)], team$rate[nrow(team)]))
