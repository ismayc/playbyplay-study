# One finding, three audiences: the end-of-quarter 2-for-1

Same analysis, three registers. Numbers from `output/` (README Findings holds
the generated originals). Corrected October 19, 2026: see the correction note
at the top of the README.

---

## For the coaching staff (one minute, decision-first)

**Should we hunt the 2-for-1?** The data cannot say for sure. The extra
possession is real, and the net edge, pooled over three NBA seasons, is an
association of about +0.2 points that the data cannot separate from
selection. The early shot costs a little in quality.

- Teams already hunt it deliberately: first shots pile up right at the
  31–33 second mark, exactly where the play calls for it.
- Teams that get a shot up with 32+ seconds left score more in the final
  minute (about **+0.8 points**), and the extra shot shows up right where it
  should (+0.9 attempts). Much of that raw gap is teams that simply had the
  ball earlier.
- **The early shot costs a little.** Shots at 28 to 35 seconds left run
  0.036 eFG below earlier shots (about 0.07 points per shot). The bad shot
  is the buzzer-beater everyone takes anyway (35%).
- **Counting both ends:** shooting early gives the opponent the ball back
  with time to answer, which claws back part of the gain. On the fairest
  comparison we can make, the net edge is about **+0.2 points per
  quarter-end**, and over three seasons its interval stays above zero
  (+0.22 [+0.10, +0.34]). Some selection remains in it.
- **Holding for the last shot is common.** About one possession in six
  that starts with 25 to 38 seconds left is held to the last 5 seconds
  (736 of 4,508 in 2023-24). Against possessions that started the same
  way and shot early, the difference is −0.18 [−0.39, +0.04] net points,
  three NBA seasons pooled. One thin group sets that sign: without the
  dead-ball starts in the earliest start band (a post hoc check), it is
  +0.22 [+0.07, +0.37]. The data cannot say whether holding costs points.
- **WNBA:** teams go quick less often (76% to 78%) and don't time their
  first shot to the 32-second mark the way NBA teams do; whether the early
  shot pays there is unsettled.

## For analytics peers

Full regular-season pbp for NBA 2023-24 (1,230 games, `PlayByPlayV3`), then
NBA 2024-25 and 2025-26 and WNBA 2024-2026 under the same definitions. Unit:
team-period, final 60s of Q1–Q3 (Q4 excluded: strategy contamination).
Treatment: first FGA ≥ 32s. Outcomes: own points *and* net points via score
deltas (FT-safe), with events in game-clock order. Bootstrap CIs (4,000 reps; the review checks and the hold design resample
games).
Selection is the elephant: possession timing is not random, so we report a
restricted 20–45s comparison. In 2023-24 both gaps survive it, own points
+0.49 [+0.36, +0.64] and net +0.24 [+0.03, +0.44]; pooled over three NBA
seasons the restricted net gap is +0.22 [+0.10, +0.34], but a placebo split
inside the treated arm (36-45 vs 32-36 s) gives a gap of similar size and
tighter windows around 32 s shrink it toward zero, so residual selection
remains. The early shot's eFG cost is −0.036 [−0.064, −0.009]. A
possession-level rebuild (pbpstats rows, built for every season and checked
against the bulk archive) splits the team with the ball at the 40s mark:
quick 84.5% / normal 14.9% / full clock 0.7% in 2023-24. The "full clock"
arm was published as "hold"; it reaches 15 s only through a shot-clock
reset, so it is not a hold. The hold decision is measured on possessions
that start at 25-38 s (pre-specified in docs/design.md): holds are common,
and stratified by start band and live- or dead-ball start, shoot early minus
hold pools to −0.18 [−0.39, +0.04] in the NBA; that sign comes from one
cell, dead-ball starts in the earliest start band (5, 10, and 12 early
shots by season), and without it (post hoc) the pooled estimate is
+0.22 [+0.07, +0.37]. In the WNBA the two
shot-timing designs disagree (quick minus full clock +0.71 [+0.25, +1.18];
restricted −0.13 [−0.36, +0.11]). Implemented in Python and R with a row-level
reconciliation gate, plus a check of every season's window points against
the NBA's liveData feed. That feed check is what caught the second ordering
bug: both implementations sorted events by action number, which let
late-inserted events zero 15% of the 2023-24 windows. A two-implementation
gate cannot see an error both implementations share.

## For the executive summary (four bullets)

- The 2-for-1 adds a real extra possession at a small shot-quality cost;
  the opponent's reply claws back part of the value, and the net edge
  (~+0.2 points per quarter-end), pooled over three NBA seasons, is an
  association the data cannot separate from selection.
- Holding for the last shot is common; the comparison with shooting early
  turns on one thin group of possessions, and the data cannot say whether
  holding costs points.
- Coaches already run the 2-for-1 on schedule; the WNBA runs it less often
  and less precisely.
- The published numbers were corrected on October 19, 2026, after an
  independent data feed exposed an event-ordering bug that understated the
  2-for-1's value.
