# Play-by-play study: does the end-of-quarter 2-for-1 pay?

A full-season play-by-play study in the [basketball-data-science](https://github.com/ismayc/basketball-data-science)
family: event data turned into a basketball decision.

**The question.** With 30–40 seconds left in a quarter, a team with the ball can
shoot quickly (hoping to get one more possession before the buzzer, two shots for
the opponent's one) or hold for the last shot and deny the opponent any reply.
Coaches genuinely disagree. This measures both sides of the trade on a full season,
then repeats it on two more NBA seasons and three WNBA seasons.
<!-- gen:correction -->
> **Correction, October 19, 2026.** The 2023-24 window points were computed
> with events in action-number order. The feed inserts late events with a high
> action number but an early clock, and those carried the period-end score back
> to the start of the window, so 1,089 of 7,221 team-periods
> (15%) had wrong window points. An independent feed (the
> NBA's liveData play-by-play) exposed it; events are now in game-clock order,
> and every season is checked against that feed. Every estimate moved in the <abbr title="Shooting early with 25-36 seconds left in a period so your team gets two possessions to the opponent's one before the buzzer.">2-for-1</abbr>'s favor.
> Published → corrected (95% <abbr title="Confidence interval.">CI</abbr>):
>
> - Own-points gap: +0.579 [+0.476, +0.680] → **+0.778 [+0.680, +0.876]**
> - Net-points gap: +0.679 [+0.541, +0.818] → **+0.828 [+0.672, +0.980]**
> - Restricted net gap: +0.188 [-0.002, +0.378] → **+0.235 [+0.029, +0.441]**
> - Quick minus full clock (decision team; published as "quick minus hold"): +0.69 [+0.23, +1.20] → **+0.92 [+0.35, +1.51]**
>
> The restricted net gap's interval now excludes zero, which reverses the earlier conclusion that one season could not distinguish it from zero. The
> same change sorts each table before bootstrapping, since the published
> intervals came from a row order that changed between runs.
>
> A second pass the same day fixed how scores are read from the feed: only
> made shots and free throws set the score, each only for the scoring team,
> and the score never falls (Instant Replay rows carried stale scores, and
> free throws at one clock reading could arrive out of order). It changed
> 28 of 26,523 team-periods across all six league-seasons
> (0.11%); the figures above include it. Full table:
> `output/correction_2026-10-19.csv`.
<!-- /gen:correction -->

---

<!-- terms -->
> **Terms used in this analysis.** Dotted-underlined terms anywhere below repeat these definitions on hover ([full glossary](https://github.com/ismayc/basketball-data-science/blob/main/docs/glossary.md)).
>
> - **FGA**: Field-goal attempts.
> - **eFG%**: Effective field-goal percentage: field-goal percentage with made threes counted 1.5x, putting twos and threes on one points scale.
> - **2-for-1**: Shooting early with 25-36 seconds left in a period so your team gets two possessions to the opponent's one before the buzzer.
> - **CI**: Confidence interval.
<!-- /terms -->

## 1. What play-by-play data is publicly available?

| Source | Content | Public? | Used |
|---|---|---|---|
| **`PlayByPlayV3`** (stats.nba.com) | Every logged event: period, game clock, action type, player, running score, **shot x/y + distance** | Yes, live | ✅ **primary** |
| `PlayByPlayV2` | Older schema, same events, no shot coordinates | Yes, live | ✗ |
| `ShotChartDetail` | ~102k shots/season with `LOC_X`/`LOC_Y`, zone labels, clock | Yes, live | ✗ (this study needs non-shot events too) |
| `LeagueGameFinder` | Game index by season | Yes, live | ✅ (game IDs) |
| `nbastatsv3_*` archives ([shufinskiy/nba_data](https://github.com/shufinskiy/nba_data)) | The same `PlayByPlayV3` rows, one file per league-season | Yes | ✅ games the API timed out on, checked against the harvest |
| `pbpstats_*` archives (same repository) | Possession rows with start/end times | Yes | ✅ check on the possession layer |
| NBA liveData play-by-play (via [`pbpstats`](https://github.com/dblackrun/pbpstats)) | A separate feed of the same games, running score on every action | Yes, live | ✅ possessions for every season; independent check on window points |
| ESPN PBP via `hoopR` (R) | Parallel feed, different event coding | Yes | ✗ |

All are reached through the [`nba_api`](https://github.com/swar/nba_api) Python
package, which is an unofficial but well-maintained wrapper over the same public
`stats.nba.com` endpoints the league's own site calls.

<!-- gen:coverage -->
**Coverage:** every regular-season game of six league-seasons, 4,546
games in all: NBA 2023-24 (1,230); NBA 2024-25 (1,230); NBA 2025-26 (1,230); WNBA 2024 (240); WNBA 2025 (286); WNBA 2026 (330). Sections 1-5 of the findings are NBA 2023-24
(1,230 games); sections 6 and 7 use all six.
<!-- /gen:coverage -->

Worth noting for the tracking question: `PlayByPlayV3` carries `xLegacy`/`yLegacy`
court coordinates on shot events. That is genuine spatial data, live and current,
unlike raw tracking, which is only available as a frozen 2015-16 archive (see
[tracking-study](https://github.com/ismayc/tracking-study)).

---

## 2. Pipeline

```
python/seasons.py                 the six league-seasons and where each one's files live
python/01_harvest_pbp.py          stats.nba.com -> data/raw_pbp/<game_id>.parquet  (resumable)
python/01b_import_v3_archive.py   V3 archive -> data/raw_pbp/ for games the API timed out on
python/02_analysis.py             -> output/ (NBA 2023-24) or output/seasons/<tag>/
R/02_analysis.R                   independent R/tidyverse implementation -> *_r.csv
python/04_reconcile.py            compares Python and R (--all, --pooled, --decision, --hold, --sensitivity)
python/07_build_possessions.py    pbpstats possessions -> data/possessions/<tag>.parquet
python/05_possession_analysis.py  team with the ball at 40s (--source archive | built)
R/05_possession_analysis.R        independent R version of the built source
python/06_team_quarter.py         teams and quarters (R/06_team_quarter.R: R version)
python/08_reconcile_possessions.py  built possessions vs the archive
python/10_check_sources.py        window points vs the NBA liveData feed, every season
python/09_seasons.py, R/09_pooled.R  cross-season table and pooled estimates
python/11_correction.py           2026-10-19 correction: published vs corrected
python/13_hold_decision.py, R/13_hold_decision.R  hold for the last shot (docs/design.md)
python/14_sensitivity.py, R/14_sensitivity.R      shot-quality cost, window checks, heaves, fouls
python/03_findings.py             -> writes the Findings section of this README
```

```bash
pip install -r requirements.txt
Rscript -e 'install.packages(c("tidyverse","nanoparquet"))'
python python/01_harvest_pbp.py --season 2023-24          # ~20 min, rate-limited
python python/01_harvest_pbp.py --league wnba --season 2025
python python/02_analysis.py [--league wnba --season 2025]
Rscript R/02_analysis.R [wnba 2025]
Rscript R/05_possession_analysis.R && Rscript R/06_team_quarter.R && Rscript R/09_pooled.R
python python/13_hold_decision.py && Rscript R/13_hold_decision.R
python python/14_sensitivity.py && Rscript R/14_sensitivity.R
python python/04_reconcile.py --all --pooled --decision --hold --sensitivity --teams
python python/03_findings.py
```

The reconciliation is not ceremonial. The Python implementation originally
sorted events by `actionNumber` **as text** (`"100"` before `"2"`), which
scrambled the score forward-fill and corrupted every window score. The bug was
caught in review by re-deriving the table with a numeric sort; the independent
R implementation now guards that class of error permanently, the same
discipline as [jersey-height-study](https://github.com/ismayc/jersey-height-study).

A second-implementation check cannot catch an error both implementations
share, though. Both ordered events by `actionNumber`, and both were wrong in
the same way (see the correction at the top). An independent *feed*, the NBA's
liveData play-by-play, found it; `python/10_check_sources.py` now runs that
comparison on every season.

Bootstraps cannot match draw for draw across languages, so the gate checks
row-level tables, counts, and point estimates exactly and each interval
endpoint within a tenth of the Python interval's width (before the outside
review it checked only that the two intervals overlapped). R covers every published
table except the bulk-archive version of the decision-team table, which
`python/08_reconcile_possessions.py` checks against the built version.

One parquet per game, so an interrupted harvest resumes and the analysis never
re-hits the network.

---

## 3. Method and every judgment call

| Decision | Value | Why |
|---|---|---|
| Periods | **1–3 only** | Q4 is contaminated by score-margin strategy, intentional fouling, and clock-stopping that have nothing to do with <abbr title="Shooting early with 25-36 seconds left in a period so your team gets two possessions to the opponent's one before the buzzer.">2-for-1</abbr> |
| Window | **final 60 seconds** | Wide enough to contain the whole decision, narrow enough that the rest of the quarter does not dilute it |
| Treatment | **first <abbr title="Field-goal attempts.">FGA</abbr> at ≥ 32s** | Conventional threshold: enough for a 24-second opponent possession plus a final possession of your own |
| Outcome | **score delta**, not summed shot values | Free throws in this feed carry an *empty* `shotResult`, so summing shot values would silently drop every and-1 and shooting foul. Score deltas capture all scoring |
| Second outcome | **net points** (own minus opponent, same window) | Holding for the last shot is valuable *because it denies the opponent a reply*: an own-points outcome misses the entire cost side of the trade. Both outcomes are reported |
| Score handling | forward-fill across the game, **in game-clock order** | Scores are only stamped on scoring events; the fill runs across the whole game, not within period, because periods start from the running total. Events are ordered by the clock (action number only breaks ties), because the feed inserts late events with a high action number but an early clock |
| Uncertainty | **bootstrap**, not a t-test | Points in a 60-second window are a small, lumpy, non-normal count (0, 2, 3, 5…) |
| Unit of analysis | team-period | One row per team per period, not per game |

### The confound this design cannot remove

**A team can only run a <abbr title="Shooting early with 25-36 seconds left in a period so your team gets two possessions to the opponent's one before the buzzer.">2-for-1</abbr> if it happens to have the ball early in the window.**
Which teams have the ball at 40 seconds is not random. They likely just got a stop,
and may be attacking an unset defense.

This is stated up front rather than buried, a restricted-sample sensitivity analysis
is reported alongside the headline, and the write-up does not claim a causal effect.

---

## 4. Limitations

1. **Observational, not causal.** See above. The treatment is chosen by teams, not
   assigned.
2. **Possession is inferred from shots, not tracked**, in the original design.
   Now addressed: Finding 4 redoes the analysis on real possession rows and
   quantifies exactly how often this proxy misread the choice (<!-- gen:proxy -->it flags 82% of
   true quick attempts, but only 50% of full-clock possessions<!-- /gen:proxy -->).
3. **Recent seasons only.** Three NBA seasons (2023-24 to 2025-26) and three
   WNBA seasons (2024 to 2026). No test across older eras or rule changes.
4. **No score-margin control.** A team down 20 behaves differently from a tied team.
   Not conditioned on, in any design, including the hold design of section 7.
5. **<abbr title="Effective field-goal percentage: field-goal percentage with made threes counted 1.5x, putting twos and threes on one points scale.">eFG%</abbr> ignores free throws.** The shot-quality comparison uses field goals only,
   so it understates the value of drawing a shooting foul on a drive.
6. **Team quality is not controlled.** Good offenses both score more and are more
   likely to have the ball, which inflates the raw gap.

---

## Extension: teams and quarters

<!-- gen:extension -->
`python/06_team_quarter.py` (gated, wired into `run_checks.sh`) joins the
committed window table back to team identities and asks who hunts the
<abbr title="Shooting early with 25-36 seconds left in a period so your team gets two possessions to the opponent's one before the buzzer.">2-for-1</abbr> (Sacramento 85% to Chicago 73%; league 77.7%)
and whether the quarter matters (it barely does: 78.4% / 78.0% / 76.8%
across Q1-Q3, with the payoff ordering intact in each). Outputs:
`output/team_2for1.csv`, `output/quarter_2for1.csv`.
<!-- /gen:extension -->

## Findings

Based on **1,230 games** of 2023-24 play-by-play (sections 1-5; section 6
adds two more NBA seasons and three WNBA seasons, and section 7 uses all six).
Every number is generated by `python/03_findings.py` from `output/`, not typed
by hand.

Three clock rules appear below, and each table names the one it uses. The
glossary's <abbr title="Shooting early with 25-36 seconds left in a period so your team gets two possessions to the opponent's one before the buzzer.">2-for-1</abbr> is a shot with about 25 to 36 seconds left. Sections 1 to 3
split team-periods by whether the first shot of the final minute came with 32
or more seconds left. Section 4 calls a possession "quick" when the team with
the ball at the 40-second mark ends it with 28 or more seconds left. Section 7
studies the team that gets the ball with 25 to 38 seconds left.

### 1. Teams really do hunt the 2-for-1

Of the 7,221 team-periods with a shot in the
final 60 seconds of Q1–Q3, **78%** took their first shot with 32 or more
seconds left.

The share alone is weak evidence, because a team that has the ball early in the
window has more time in which to shoot. The strong evidence is a **local spike
exactly at the threshold**:

| First shot at | Mean team-periods per second |
|---|---|
| 22–30s (the wait) | 68 |
| **31–33s (the threshold)** | **201** |
| 36–40s (earlier in the window) | 147 |

Teams bunch at 31–33 seconds **1.37× more** than at 36–40 seconds,
even though a first shot can come from more possessions in the earlier band, so
it should be higher if nothing special happened at 32. That discontinuity is the
behavior itself, visible in the raw counts rather than assumed: coaches are
running this play deliberately. See `figures/fig1_first_shot_timing.png`.

### 2. An early first shot is associated with more points, on both sides of the ball

| | First shot 32-60s | First shot under 32s |
|---|---|---|
| Team-periods | 5,614 | 1,607 |
| Mean points in window | **2.886** | **2.108** |
| Mean opponent points | **2.682** | **2.732** |
| Mean **net** points | **+0.204** | **-0.624** |
| Mean field-goal attempts | **2.47** | **1.52** |
| Effective FG% | **0.506** | **0.436** |

These arms are not "<abbr title="Shooting early with 25-36 seconds left in a period so your team gets two possessions to the opponent's one before the buzzer.">2-for-1</abbr>" and "hold". 76% of the first-shot-32-60s
team-periods took that shot with 40 or more seconds left, before any <abbr title="Shooting early with 25-36 seconds left in a period so your team gets two possessions to the opponent's one before the buzzer.">2-for-1</abbr>
choice exists, and 48% of the under-32s team-periods first shot with
under 20 seconds left (21% with under 5), mostly because they got the ball
late. So the raw gaps below compare having the ball early with getting it late.

Own-points difference: **+0.778** per team-period
(95% bootstrap <abbr title="Confidence interval.">CI</abbr> [+0.680, +0.876], excludes zero,
4,000 resamples).

**Why net matters:** the case for holding the ball is that it denies the
opponent a reply, so an outcome that only counts a team's own points misses
half the trade. On net points the raw gap is **+0.828**
(95% <abbr title="Confidence interval.">CI</abbr> [+0.672, +0.980]). Read the
sensitivity analysis below before taking either raw gap at face value.

The mechanism is visible in the <abbr title="Field-goal attempts.">FGA</abbr> row: roughly
**+0.94 extra shots** per window. That is the extra
possession, showing up where it should.

### Sensitivity: narrowing the selection gap

Restricting to team-periods whose first shot came between 20 and 45 seconds (so both groups had the ball at broadly similar times), the own-points gap is **+0.495** (95% <abbr title="Confidence interval.">CI</abbr> [+0.359, +0.636], excludes zero) and the net gap is **+0.235** (95% <abbr title="Confidence interval.">CI</abbr> [+0.029, +0.441], excludes zero; n = 2,199 vs 842).

Both gaps shrink under the restriction, which is what you would expect if part of the headline gap is selection rather than strategy. The own-points advantage survives, and so does the net advantage, though at 48% of the own-points size: the extra possession is real, and the opponent's reply claws back part of its value.

The 20-45 second window is one choice among several. The table below moves it (NBA, three seasons pooled, net points, 95% CIs resampling games):

| Comparison (first-shot seconds) | Team-periods | Net gap [95% <abbr title="Confidence interval.">CI</abbr>] |
|---|---|---|
| published 32-45 vs 20-32 | 6,509 vs 2,544 | +0.223 [+0.096, +0.358] |
| donut 32-45 vs 20-28 | 6,509 vs 1,003 | +0.289 [+0.107, +0.464] |
| placebo 36-45 vs 32-36 | 4,256 vs 2,253 | +0.193 [+0.047, +0.341] |
| placebo 40-45 vs 32-40 | 2,453 vs 4,056 | +0.182 [+0.034, +0.330] |
| tighter 32-40 vs 24-32 | 4,056 vs 2,180 | +0.109 [-0.036, +0.245] |
| tighter 32-38 vs 26-32 | 3,177 vs 1,916 | +0.056 [-0.093, +0.210] |
| tighter 32-36 vs 28-32 | 2,253 vs 1,541 | +0.053 [-0.116, +0.217] |
| published, heave periods dropped | 5,735 vs 2,231 | +0.238 [+0.101, +0.374] |

A placebo split inside the 32+ arm, where both sides are <abbr title="Shooting early with 25-36 seconds left in a period so your team gets two possessions to the opponent's one before the buzzer.">2-for-1</abbr> by the study's rule (36-45 against 32-36), gives +0.19 [+0.05, +0.34], about the size of the headline +0.22 [+0.10, +0.36], and the gap shrinks as the window tightens around 32 seconds, where every interval includes zero. That pattern fits residual selection: an earlier first shot usually means the team had the ball earlier, and the restriction does not hold that fixed. It could also partly reflect more time for the second possession. Either way, the restricted gap narrows selection but does not remove it, so it is an association, not the effect of the choice.

Two more checks. Dropping every game-period with a field-goal attempt of 35 feet or more in the last 3 seconds leaves the pooled gap at +0.24 [+0.10, +0.37], so end-of-quarter heaves do not drive it. Fouls to give are not modeled, and the arms differ in them: in 2023-24 the opponent committed 0.12 personal fouls per window when the first shot came at 32+ seconds and 0.21 otherwise. Both checks are in `output/window_sensitivity.csv` and `output/fouls_to_give.csv`.

### 3. The early shot's quality cost is small, not zero

The standard objection to the <abbr title="Shooting early with 25-36 seconds left in a period so your team gets two possessions to the opponent's one before the buzzer.">2-for-1</abbr> is that you rush a worse shot to create
the extra possession.

| Seconds left | Effective FG% | Attempts |
|---|---|---|
| 0–3s | 0.347 | 3,818 |
| 4–7s | 0.495 | 953 |
| 8–11s | 0.522 | 689 |
| 12–15s | 0.535 | 570 |
| 16–19s | 0.542 | 492 |
| 20–23s | 0.556 | 506 |
| 24–27s | 0.539 | 747 |
| 28–31s | 0.520 | 1,331 |
| 32–35s | 0.520 | 1,394 |
| 36–39s | 0.571 | 943 |
| 40–43s | 0.532 | 850 |
| 44–47s | 0.542 | 947 |
| 48–51s | 0.569 | 920 |
| 52–55s | 0.559 | 904 |
| 56–59s | 0.562 | 931 |

Shots with 28 to 35.99 seconds left, where <abbr title="Shooting early with 25-36 seconds left in a period so your team gets two possessions to the opponent's one before the buzzer.">2-for-1</abbr> launches land, have **<abbr title="Effective field-goal percentage: field-goal percentage with made threes counted 1.5x, putting twos and threes on one points scale.">eFG%</abbr> 0.520** (2,725 attempts) against **0.556** for shots with 36 to 59.99 seconds left (5,495 attempts): a difference of **-0.036** (95% <abbr title="Confidence interval.">CI</abbr> [-0.064, -0.009], resampling games), or -0.07 points per shot. Pooled over three NBA seasons it is -0.034 [-0.050, -0.018]. So the early shot does cost something: it is a slightly worse shot. The cost is small next to what the early shot buys: about 0.07 points per shot, against a pooled net edge of +0.22 points per window.

The worst shot is the buzzer-beater: **<abbr title="Effective field-goal percentage: field-goal percentage with made threes counted 1.5x, putting twos and threes on one points scale.">eFG%</abbr> 0.347** in the last four
seconds, and that heave gets taken either way. So the <abbr title="Shooting early with 25-36 seconds left in a period so your team gets two possessions to the opponent's one before the buzzer.">2-for-1</abbr> trades a slightly
worse shot for an extra possession; it does not trade a good shot for a bad one.

### 4. Possession-level design: the team with the ball at 40 seconds

The proxy limitation is closed with real possessions (pbpstats rows with
start and end times, built for every season by `python/07_build_possessions.py`
and checked against the bulk archive, which covers 1,228 of
1,230 games of 2023-24). At the 40-second mark of every
Q1–Q3, one team has the ball. 3,690 such possessions, split by when they
ended:

| Choice | n | Share | Net pts from 40s | Later possessions | ended in TO |
|---|---|---|---|---|---|
| **Quick** (ends with ≥28s left) | 3,118 | **84.5%** | **+0.58** | 1.12 | 11.8% |
| Normal (16–27s) | 548 | 14.9% | -0.03 | 0.76 | 9.1% |
| Full clock (ends with ≤15s left) | 24 | 0.7% | -0.33 | 0.29 | 8.3% |

The third arm was called "hold" until November 28, 2026. It is not a hold
for the last shot. A possession already live at 40 seconds has a fresh shot
clock that runs out at about 16 seconds, so it reaches 15 seconds only through
a shot-clock reset (an offensive rebound, a foul, a kicked ball); the shortest
one lasted 25 seconds. The 24 cases are possessions that used the
full shot clock and got a reset. The real hold decision belongs to the team
that gets the ball after the mark, and section 7 measures it.

1. Teams with the ball at 40 seconds end the possession by the 28-second mark
   84% of the time.
2. **The mechanism is measured directly**: quick teams average
   1.12 further possessions after the mark against
   0.29 for the full-clock group (a possession counts
   if it produced a shot, a free-throw trip, or a turnover).
3. Quick minus full clock on net points from the mark:
   **+0.92 [+0.37, +1.54]**, with
   24 full-clock possessions. This compares shooting early with
   using the whole shot clock plus a reset, not with holding for the last shot.
   (The bulk archive's version of the same table gives
   +0.92 [+0.35, +1.51], the value in the
   correction note; the two sources differ only in how they draw a period's
   last possession, `python/08_reconcile_possessions.py`.)

The first-shot proxy, scored against these possessions: it flags
82% of quick possessions but leaves unflagged
only 50% of full-clock ones.

### 5. What this does not establish

The treatment is not randomly assigned, and the biggest confound is possession
timing: a team that does not get the ball until 20 seconds remain *cannot* run a
<abbr title="Shooting early with 25-36 seconds left in a period so your team gets two possessions to the opponent's one before the buzzer.">2-for-1</abbr>, and is not comparable to one that had it at 40 seconds. Some of the gap is
therefore selection: teams with the ball earlier were more likely to have just
gotten a stop, and may be in transition against an unset defense.

The restricted comparison narrows that gap but does not close it, and the
placebo split in section 2 says some selection remains. The supported
statement is: **teams that shoot early score more in the window, the extra
possession is real and measurable, and the early shot is slightly worse than an ordinary shot (section 3), a small cost next to the extra possession. On net points, in the comparable sample, the gap is smaller but its interval excludes zero, and pooled over three NBA seasons (section 6) it stays above zero.** That is an
association. Score margin, team quality, and how the possession started are
not held fixed here; section 7 conditions on start time and start type (live
ball or dead ball) for the hold decision.

### 6. Three seasons, two leagues

The study now covers NBA 2023-24 to 2025-26 and
WNBA 2024 to 2026,
every regular-season game, with the same definitions. The WNBA plays 10-minute
quarters but the same 24-second shot clock, so the 60-second window and
32-second threshold carry over unchanged. Possessions for every season come
from the pbpstats library (`python/07_build_possessions.py`), checked against
the bulk archive on the seasons it covers (`python/08_reconcile_possessions.py`:
the quick/normal/full-clock call agrees on 99.97% or more of decision periods).

| League-season | Games | First shot ≥ 32s | 31-33s spike | Quick share | Full clock | Restricted net gap [95% <abbr title="Confidence interval.">CI</abbr>] | Quick minus full clock, net [95% <abbr title="Confidence interval.">CI</abbr>] |
|---|---|---|---|---|---|---|---|
| NBA 2023-24 | 1,230 | 77.7% | 1.37 | 84.5% | 24 | +0.24 [+0.03, +0.44] | +0.92 [+0.37, +1.54] |
| NBA 2024-25 | 1,230 | 78.5% | 1.27 | 82.4% | 50 | +0.13 [-0.08, +0.33] | +0.77 [+0.32, +1.23] |
| NBA 2025-26 | 1,230 | 78.0% | 1.19 | 83.0% | 48 | +0.30 [+0.09, +0.52] | +0.42 [-0.12, +0.96] |
| WNBA 2024 | 240 | 74.8% | 0.79 | 76.4% | 16 | +0.47 [+0.01, +0.92] | +1.25 [+0.51, +2.00] |
| WNBA 2025 | 286 | 72.0% | 0.65 | 78.3% | 16 | -0.32 [-0.70, +0.07] | +0.62 [-0.36, +1.54] |
| WNBA 2026 | 330 | 73.8% | 0.86 | 76.4% | 19 | -0.36 [-0.73, +0.04] | +0.32 [-0.35, +1.00] |

Pooled within each league (bootstrap 95% CIs; R reproduces every estimate
exactly and every interval endpoint within 10% of the interval's width,
`python/04_reconcile.py --pooled`):

| Seasons | Own-points gap | Net gap | Restricted net gap | Quick minus full clock, net |
|---|---|---|---|---|
| NBA 2023-24 to 2025-26 | +0.75 [+0.70, +0.81] | +0.81 [+0.72, +0.90] | +0.22 [+0.10, +0.34] | +0.65 [+0.33, +0.95] |
| WNBA 2024 to 2026 | +0.54 [+0.43, +0.65] | +0.56 [+0.40, +0.72] | -0.13 [-0.36, +0.11] | +0.71 [+0.25, +1.18] |

1. **NBA.** **The quick rate is not still rising** (82.4% to 84.5% across the three seasons). The 31-33s spike went from 1.37× to 1.19× the 36-40s rate. The study computes no interval for that ratio, so the drop does not establish that the bunching is fading.
2. **NBA, the open question from one season.** Pooled over three seasons, the restricted-sample net gap is **+0.223 [+0.100, +0.344]**, which excludes zero. Section 2's window checks still apply: it is an association that narrows selection, not the effect of the choice. Quick minus full
   clock for the team with the ball at 40 seconds pools to
   **+0.65 [+0.33, +0.95]** net points over
   122 full-clock possessions.
3. **WNBA.** Teams go quick less often than in the NBA
   (76.4% to 78.3%) and do not
   bunch at the threshold at all (the 31-33s spike never exceeds
   0.86× the 36-40s rate).
4. **The two WNBA comparisons disagree.** Quick minus full clock for the team with the ball at 40 seconds is +0.71 [+0.25, +1.18] net points (51 full-clock possessions pooled); the shot-timing comparison restricted to first shots at 20-45s is -0.13 [-0.36, +0.11]. They answer different questions, and neither compares shooting early with holding for the last shot (section 7 does), so the WNBA reading stays open.

**Data sources for the added seasons.** stats.nba.com began timing out
partway through the NBA 2024-25 harvest, so 2,327 games came from
the V3 archive instead (`python/01b_import_v3_archive.py`; on the
601 games both sources had, all 3,508 team-periods matched in the window table). Every
season's window points were then checked against an independent feed, the
NBA's liveData play-by-play: they agree on 99.93% to 100.00% of
team-periods (`python/10_check_sources.py`).


### 7. Hold for the last shot: the team that gets the ball after the mark

The real hold decision belongs to a team that gets the ball with about 25 to
38 seconds left, too late for a clean <abbr title="Shooting early with 25-36 seconds left in a period so your team gets two possessions to the opponent's one before the buzzer.">2-for-1</abbr>: hold for the last shot, or play
the possession and give the opponent the ball back with time to use it. The
design was written down before any outcome comparison was run
(`docs/design.md`, November 28, 2026, after the earlier results were known).
Sample: every Q1-Q3 possession that starts with 25 to 38 seconds left. **Hold**:
it ends with 5 seconds or less left. **Shoot early**: it ends with 20 or more
seconds left, so the opponent gets a possession with time for a normal set.
Outcome: net points for the team with the ball from the possession start to
the end of the period. Intervals resample games. `python/13_hold_decision.py`
and `R/13_hold_decision.R` are separate implementations; counts and estimates
match exactly, and interval endpoints within 10% of the width.

Holds are common. In NBA 2023-24, 736 of
4,508 such possessions ended with 5 seconds or less left:

| League-season | Possessions | Hold | Shoot early | Neither | Live-ball start |
|---|---|---|---|---|---|
| NBA 2023-24 | 4,508 | 736 (16.3%) | 1,777 | 1,995 | 41% |
| NBA 2024-25 | 4,407 | 760 (17.2%) | 1,746 | 1,901 | 41% |
| NBA 2025-26 | 4,443 | 708 (15.9%) | 1,796 | 1,939 | 41% |
| WNBA 2024 | 756 | 131 (17.3%) | 290 | 335 | 46% |
| WNBA 2025 | 899 | 170 (18.9%) | 331 | 398 | 40% |
| WNBA 2026 | 1,036 | 186 (18.0%) | 406 | 444 | 38% |
| NBA pooled | 13,358 | 2,204 (16.5%) | 5,319 | 5,835 | 41% |
| WNBA pooled | 2,691 | 487 (18.1%) | 1,027 | 1,177 | 41% |

Teams choose the arm, and the arms start differently. A possession that starts
at 34 to 38 seconds cannot reach 5 seconds left without a shot-clock reset, so
holds pile up in the early start bands; and a live-ball start (a defensive
rebound or a steal) invites a quick shot. The headline estimate therefore
compares holds with early shots inside the same start band (25-27, 28-30,
31-33, 34-38 seconds) and start type, weighting each cell by its holds. Score
margin, lineups, and team quality are not held fixed.

| Shoot early minus hold, net points | Raw [95% <abbr title="Confidence interval.">CI</abbr>] | Same start band and type [95% <abbr title="Confidence interval.">CI</abbr>] | Holds left out | Same, secondary rule [95% <abbr title="Confidence interval.">CI</abbr>] |
|---|---|---|---|---|
| NBA 2023-24 | +0.32 [+0.16, +0.47] | +0.34 [+0.09, +0.61] | 262 | +0.40 [+0.10, +0.67] |
| NBA 2024-25 | +0.27 [+0.11, +0.42] | +0.00 [-0.34, +0.36] | 5 | +0.01 [-0.33, +0.36] |
| NBA 2025-26 | +0.17 [+0.03, +0.32] | -0.41 [-0.73, -0.09] | 1 | -0.42 [-0.71, -0.10] |
| WNBA 2024 | -0.03 [-0.36, +0.28] | +0.04 [-0.65, +0.72] | 89 | +0.03 [-0.61, +0.66] |
| WNBA 2025 | +0.05 [-0.26, +0.36] | +0.40 [-0.12, +0.92] | 115 | +0.48 [-0.18, +1.13] |
| WNBA 2026 | +0.19 [-0.09, +0.47] | -0.06 [-0.69, +0.59] | 90 | +0.40 [-0.17, +0.99] |
| NBA pooled | +0.25 [+0.16, +0.34] | -0.18 [-0.39, +0.04] | 0 | -0.14 [-0.35, +0.07] |
| WNBA pooled | +0.08 [-0.09, +0.25] | +0.08 [-0.28, +0.41] | 200 | -0.17 [-0.66, +0.32] |

The secondary rule calls a possession "shoot early" when it ends within 8
seconds of its start. "Holds left out" are holds in cells with fewer than 10
possessions in either arm.

What it finds. The raw comparison favors shooting early in the NBA
(+0.25 [+0.16, +0.34] pooled), but much of that is how the
possession started. Inside the same start band and start type, the pooled NBA
estimate is **-0.18 [-0.39, +0.04]**, which
is not distinguishable from zero in this data; the pooled WNBA estimate is
**+0.08 [-0.28, +0.41]**, which is not distinguishable from zero in this data.
The NBA seasons do not agree with each other: at least one season favors shooting early and at least one favors holding. The comparison is thin where holds are common. The cells, NBA pooled:

| Start | Start type | Holds | Shot early | Net, hold | Net, shot early |
|---|---|---|---|---|---|
| 25-27 s | dead | 794 | 27 | +0.56 | -0.33 |
| 25-27 s | live | 436 | 255 | +0.45 | +0.72 |
| 28-30 s | dead | 489 | 121 | +0.33 | +0.35 |
| 28-30 s | live | 204 | 541 | +0.16 | +0.72 |
| 31-33 s | dead | 168 | 518 | +0.18 | +0.50 |
| 31-33 s | live | 47 | 736 | +0.19 | +0.71 |
| 34-38 s | dead | 55 | 1,867 | +0.78 | +0.62 |
| 34-38 s | live | 11 | 1,254 | +1.55 | +0.82 |

36% of NBA holds come from dead-ball starts at
25-27 seconds, where only 27 possessions shot early
(5, 10, and 12 by season), so the stratified estimate leans on a small comparison
group. That one cell sets the sign of the pooled NBA estimate. Without it (a post hoc check, made after the results above were known and not part of `docs/design.md`), the pooled estimate is **+0.22 [+0.07, +0.37]** (`output/hold_decision_estimates.csv`, estimator `stratified_post_hoc_without_dead_25_27`). The seasons that disagree split on that cell too: 2023-24, the season that favors shooting early, leaves it out (only 5 possessions shot early, under the 10-possession minimum), while 2025-26, which favors holding, keeps it. The supported reading: holding for the last shot is a common choice, and this data cannot say whether it costs points.
