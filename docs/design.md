# Design: the hold-for-the-last-shot comparison

Written November 28, 2026, before any outcome comparison for this design was
computed. Implemented in `python/13_hold_decision.py` and, independently, in
`R/13_hold_decision.R`; `python/04_reconcile.py --hold` compares the two.

## Amendment note (November 28, 2026)

The earlier decision-team design (`python/05_possession_analysis.py`) took
the team whose possession was live at the 40-second mark and called its
possession a "hold" when it ended with 15 seconds or less left. That arm
definition was an artifact. A possession that is already live at 40 seconds
has a fresh shot clock that runs out at about 16 seconds, so it can only
reach 15 seconds through a shot-clock reset (an offensive rebound, a foul, a
kicked ball) or a lag in the scoring event. The committed outputs confirm it:
the shortest such "hold" lasted 25 seconds in every one of the six
league-seasons, and 14 of the 24 NBA 2023-24 cases ended at 13 to 15 seconds.
The counts 24, 50, and 48, and the text built on them ("genuine holds are
nearly extinct", "the debate is over in practice", "its control group
disappears", "the holdouts came back"), described that artifact, not the
choice to hold for the last shot. The old arm is renamed **full clock**
(the possession used most of its shot clock past the mark) and kept only as
a description of the 40-second-mark possession.

This design was written after the earlier results were known: the old
quick-minus-full-clock gaps, the shot-timing comparisons, and the outside
review of November 28, 2026, which reported that Q1-Q3 possessions starting
with 25 to 38 seconds left number 4,508 in NBA 2023-24, of which 736 end with
5 seconds or less left. The counts of each arm by start second were looked at
before the arm rule was fixed (they are not outcomes). No outcome comparison
for this design was computed before this file was written.

## Question

A team that gets the ball with about 25 to 38 seconds left in a quarter
(after the 40-second mark, too late for a clean 2-for-1) can hold for the
last shot, so the opponent gets no real reply, or play the possession
normally and give the opponent the ball back with time to use it. Which
choice is associated with more net points for that team by the end of the
period?

## Unit and sample

- Possessions from the pbpstats-library tables in `data/possessions/`
  (`07_build_possessions.py`), every league-season in `python/seasons.py`
  (NBA 2023-24 to 2025-26, WNBA 2024 to 2026).
- Periods 1 to 3 only (Q4 excluded for the same reason as the rest of the
  study).
- Possessions whose start time (`start_secs`, whole seconds as pbpstats
  records them) is 25 to 38 seconds, inclusive. Both teams' possessions are
  eligible, so one period can contribute more than one possession; the
  interval accounts for that by resampling games.

## Arms

- **Hold**: the possession ends with 5 seconds or less left
  (`end_secs <= 5`).
- **Shoot early**: the possession ends with 20 seconds or more left
  (`end_secs >= 20`). Why this rule: the case for holding is that it denies
  the opponent a reply, so the comparison arm is defined by what the
  opponent gets back, a possession of 20 seconds or more, which is time for
  a normal half-court set. A rule tied to the start ("ended within 8 seconds
  of the start") would put a 38-second start that ends at 30 seconds, a
  2-for-1 attempt with a different purpose, in the same arm as a 25-second
  start that ends at 17 seconds.
- **Neither** (ends between 5 and 20 seconds left): counted and reported,
  not compared.
- Secondary rule, reported as a sensitivity row only: shoot early means the
  possession ends within 8 seconds of its start (`start_secs - end_secs <= 8`),
  hold unchanged.

## Outcome

Net points for the team with the ball (its points minus the opponent's) from
the possession start to the end of the period, including the possession
itself. Scores come from the V3 play-by-play in `data/raw_pbp/` with the
study's score-stamp rules (events in game-clock order, stamps only from made
shots and free throws of the scoring side, per-team running maximum). The
score at the start is the running score at the last event with at least
`start_secs` seconds left (the event that ended the previous possession
happens in that second); the score at the end is the last running score of
the period.

## Conditioning

Teams choose the arm, and the arms differ in how the possession started:

- **Start time band**: 25-27, 28-30, 31-33, and 34-38 seconds. A possession
  that starts at 34 to 38 seconds cannot reach 5 seconds left without a
  shot-clock reset, so holds are concentrated in the early bands.
- **Start type**: live ball when the team with the ball is credited with a
  rebound or a steal in the start second (a defensive rebound or a steal
  ended the opponent's possession); dead ball otherwise (a made basket, free
  throws, a turnover without a steal, a violation).

Estimates:

1. **Raw**: mean net points, shoot early minus hold.
2. **Stratified (headline)**: the shoot-early minus hold difference within
   each start band by start type cell, averaged with weights equal to the
   number of holds in the cell. The weights answer "for the kind of
   possessions that held, how did similar possessions that shot early do?".
   A cell with fewer than 10 possessions in either arm is left out, and the
   number of holds left out is reported.

Positive values favor shooting early.

## Interval

Bootstrap clustered by game: 4,000 resamples of games with replacement (the
two teams' possessions in a period, and the periods of a game, share game
state), percentile 95% interval. In each resample the cells and weights are
those of the full sample; a resample in which a kept cell has an empty arm
is dropped and the count of dropped resamples is reported. Each league is
also pooled over its three seasons, resampling games within the pooled set.

## Reconciliation

Python and R are written separately from the same committed inputs
(`data/possessions/*.parquet`, `data/raw_pbp/*.parquet`). Counts and point
estimates must match to 1e-9. Random draws cannot match across languages,
so each interval endpoint must match within 10% of the Python interval's
width.

## Stated limits

- Observational: teams choose to hold, and the choice is not assigned.
  Start band and start type are conditioned on; score margin, lineups,
  fouls to give, and team quality are not.
- The start second comes from pbpstats (whole seconds), so a possession that
  starts at 38.9 seconds is in the sample and one at 39.0 is not.
- The live-ball rule reads the start second only; a timeout called later in
  the possession is not a dead-ball start.
- The outcome counts the whole rest of the period, including any heave by
  either team.

## Other checks added on November 28, 2026 (results known before writing)

These answer review findings PB-2, PB-3, and PB-6; the outside review had
already reported their values, so they are checks, not pre-specified tests.
Both languages compute them (`python/14_sensitivity.py`,
`R/14_sensitivity.R`), with game-clustered intervals.

- Shot-quality cost: eFG of all Q1-Q3 window field-goal attempts with 28 to
  35.99 seconds left minus those with 36 to 59.99 seconds left, NBA 2023-24
  and pooled NBA.
- Window sensitivity of the restricted net gap (pooled NBA): the published
  20-45 window, a donut that drops 28-31.99, two placebo splits inside the
  2-for-1 arm (36-45 vs 32-35.99, 40-45 vs 32-39.99), and tighter windows
  24-40, 26-38, and 28-36.
- Heave exclusion: the restricted net gap without game-periods that have a
  field-goal attempt of 35 feet or more in the last 3 seconds.
- Fouls to give: non-shooting fouls by the opponent in the window, per
  team-period, by arm.

## Post hoc checks added on November 29, 2026 (results known before writing)

An outside recheck found that the pooled NBA stratified estimate takes its
sign from one cell. These checks were chosen after every result above was
known, so they are not pre-specified tests.

- The pooled NBA stratified estimate (primary rule) without the dead-ball
  25-27 second cell, with the same cells, weights, minimum, and
  game-clustered bootstrap otherwise: estimator
  `stratified_post_hoc_without_dead_25_27` in
  `output/hold_decision_estimates.csv` (`python/13_hold_decision.py`,
  `R/13_hold_decision.R`).
- A Pearson chi-square test that all 30 teams share one 2-for-1 rate, NBA
  2023-24: `output/team_rate_test.csv` (`python/14_sensitivity.py`,
  `R/14_sensitivity.R`).
