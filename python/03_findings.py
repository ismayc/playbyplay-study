"""Write every analysis number in the play-by-play README from computed output.

Same discipline as the jersey study: no number in the prose is typed by hand,
so the narrative cannot drift from the analysis when the data is refreshed.
Ownership covers the Findings section plus four marked regions elsewhere in
the README (<!-- gen:correction -->, <!-- gen:coverage -->, <!-- gen:proxy -->,
<!-- gen:extension -->).

The generator writes plain text; hover tooltips are re-applied afterwards by
the family glossary tool (../basketball-analysis-tools/glossary.py --sync).

Run:    python python/03_findings.py            rewrite the owned regions
        python python/03_findings.py --check    fail if the committed README
                                                (abbr tags stripped) differs
                                                from what a rewrite would say
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output"
README = ROOT / "README.md"
MARKER = "## Findings"
ABBR = re.compile(r'<abbr title="[^"]*">([^<]*)</abbr>')
# from python/13_hold_decision.py: the cell minimum and the post hoc row's name
MIN_ARM = 10
POST_HOC_NAME = "stratified_post_hoc_without_dead_25_27"

# Tricode -> the short market name used in prose.
TEAM_CITY = {
    "ATL": "Atlanta", "BOS": "Boston", "BKN": "Brooklyn",
    "CHA": "Charlotte", "CHI": "Chicago", "CLE": "Cleveland",
    "DAL": "Dallas", "DEN": "Denver", "DET": "Detroit",
    "GSW": "Golden State", "HOU": "Houston", "IND": "Indiana",
    "LAC": "LA Clippers", "LAL": "LA Lakers", "MEM": "Memphis",
    "MIA": "Miami", "MIL": "Milwaukee", "MIN": "Minnesota",
    "NOP": "New Orleans", "NYK": "New York", "OKC": "Oklahoma City",
    "ORL": "Orlando", "PHI": "Philadelphia", "PHX": "Phoenix",
    "POR": "Portland", "SAC": "Sacramento", "SAS": "San Antonio",
    "TOR": "Toronto", "UTA": "Utah", "WAS": "Washington",
}


def strip_abbr(text: str) -> str:
    return ABBR.sub(r"\1", text)


def build() -> str:
    summary = pl.read_csv(OUT / "two_for_one_summary.csv")
    boot = pl.read_csv(OUT / "bootstrap_points_diff.csv").row(0, named=True)
    boot_net = pl.read_csv(OUT / "bootstrap_net_diff.csv").row(0, named=True)
    efg = pl.read_csv(OUT / "efg_by_seconds_left.csv").sort("bucket")
    windows = pl.read_csv(OUT / "team_period_windows.csv")

    t = summary.filter(pl.col("two_for_one")).row(0, named=True)
    h = summary.filter(~pl.col("two_for_one")).row(0, named=True)

    n_games = windows["gameId"].n_unique()
    share = t["team_periods_n"] / (t["team_periods_n"] + h["team_periods_n"])

    # Behavioral evidence: a local spike in first-shot timing right at the
    # threshold. Compared against the 36-40s band, which has MORE opportunity
    # (later in the window) and so should be higher if nothing special happened
    # at 32s.
    timing = pl.read_csv(OUT / "first_shot_timing.csv")

    def band(lo: int, hi: int) -> float:
        sel = timing.filter(pl.col("bucket").is_between(lo, hi))
        return float(sel["n"].mean()) if sel.height else float("nan")

    spike = band(31, 33)
    after = band(36, 40)
    trough = band(22, 30)

    late = efg.filter(pl.col("bucket") <= 3)
    late_efg = late["efg"].mean() if late.height else float("nan")

    # PB-5: what the 32+ arm holds. Most of it shot before any 2-for-1 choice.
    treated = windows.filter(pl.col("two_for_one"))
    held = windows.filter(~pl.col("two_for_one"))
    t_40 = float((treated["first_fga_sec"] >= 40).mean())
    h_20 = float((held["first_fga_sec"] < 20).mean())
    h_5 = float((held["first_fga_sec"] < 5).mean())

    # PB-2: the shot-quality cost, from 14_sensitivity.py (game-clustered)
    cost = {r["group"]: r for r in pl.read_csv(OUT / "efg_cost.csv").iter_rows(named=True)}
    c23, cnba = cost["nba 2023-24"], cost["nba pooled"]
    pooled_nr = (pl.read_csv(OUT / "seasons_pooled.csv")
                 .filter((pl.col("league") == "nba") & (pl.col("quantity") == "net_restricted"))
                 .row(0, named=True))
    cost_excl = _excl(c23["ci_lo"], c23["ci_hi"])
    cost_text = (
        f"Shots with 28 to 35.99 seconds left, where 2-for-1 launches land, have "
        f"**eFG% {c23['efg_28_35']:.3f}** ({c23['n_28_35']:,} attempts) against "
        f"**{c23['efg_36_59']:.3f}** for shots with 36 to 59.99 seconds left "
        f"({c23['n_36_59']:,} attempts): a difference of "
        f"**{c23['diff']:+.3f}** (95% CI [{c23['ci_lo']:+.3f}, {c23['ci_hi']:+.3f}], "
        f"resampling games), or {c23['points_per_shot_diff']:+.2f} points per shot. "
        f"Pooled over three NBA seasons it is {cnba['diff']:+.3f} "
        f"[{cnba['ci_lo']:+.3f}, {cnba['ci_hi']:+.3f}]. "
        + ("So the early shot does cost something: it is a slightly worse shot. "
           if cost_excl and c23["diff"] < 0 else
           "One season of data cannot distinguish that difference from zero. ")
        + (f"The cost is small next to what the early shot buys: about "
           f"{abs(cnba['points_per_shot_diff']):.2f} points per shot, against a pooled "
           f"net edge of {pooled_nr['estimate']:+.2f} points per window."
           if abs(cnba["points_per_shot_diff"]) < abs(pooled_nr["estimate"]) else
           f"The cost, about {abs(cnba['points_per_shot_diff']):.2f} points per shot, is "
           f"not small next to the pooled net edge of {pooled_nr['estimate']:+.2f} points "
           f"per window."))

    # PB-3 and PB-6: window sensitivity, placebo, heave exclusion, fouls to give
    ws = pl.read_csv(OUT / "window_sensitivity.csv").filter(pl.col("group") == "nba pooled")
    ws_rows = "\n".join(
        f"| {r['spec']} | {r['n_treated']:,} vs {r['n_control']:,} | "
        f"{_ci(r['estimate'], r['ci_lo'], r['ci_hi'], 3)} |"
        for r in ws.iter_rows(named=True))
    wsd = {r["spec"]: r for r in ws.iter_rows(named=True)}
    pub, plc = wsd["published 32-45 vs 20-32"], wsd["placebo 36-45 vs 32-36"]
    tight = [wsd[k] for k in ("tighter 32-40 vs 24-32", "tighter 32-38 vs 26-32",
                              "tighter 32-36 vs 28-32")]
    tight_zero = all(not _excl(t["ci_lo"], t["ci_hi"]) for t in tight)
    shrinks = all(t["estimate"] < pub["estimate"] for t in tight)
    plc_excl = _excl(plc["ci_lo"], plc["ci_hi"])
    heave = wsd["published, heave periods dropped"]
    fouls = {(r["group"], r["arm"]): r for r in
             pl.read_csv(OUT / "fouls_to_give.csv").iter_rows(named=True)}
    f_t, f_h = fouls[("nba 2023-24", "first shot 32+ s")], fouls[("nba 2023-24", "first shot under 32 s")]
    window_text = (
        "The 20-45 second window is one choice among several. The table below "
        "moves it (NBA, three seasons pooled, net points, 95% CIs resampling games):\n\n"
        "| Comparison (first-shot seconds) | Team-periods | Net gap [95% CI] |\n"
        "|---|---|---|\n" + ws_rows + "\n\n"
        + ("A placebo split inside the 32+ arm, where both sides are 2-for-1 by the "
           f"study's rule (36-45 against 32-36), gives {_ci(plc['estimate'], plc['ci_lo'], plc['ci_hi'])}, "
           f"about the size of the headline {_ci(pub['estimate'], pub['ci_lo'], pub['ci_hi'])}"
           + (", and the gap shrinks as the window tightens around 32 seconds, where "
              "every interval includes zero" if (tight_zero and shrinks) else "")
           + ". That pattern fits residual selection: an earlier first shot usually "
           "means the team had the ball earlier, and the restriction does not hold "
           "that fixed. It could also partly reflect more time for the second "
           "possession. Either way, the restricted gap narrows selection but does "
           "not remove it, so it is an association, not the effect of the choice."
           if plc_excl else
           "The placebo split inside the 32+ arm (36-45 against 32-36) gives "
           f"{_ci(plc['estimate'], plc['ci_lo'], plc['ci_hi'])}, which this data "
           "cannot distinguish from zero.")
        + f"\n\nTwo more checks. Dropping every game-period with a field-goal attempt "
        f"of 35 feet or more in the last 3 seconds leaves the pooled gap at "
        f"{_ci(heave['estimate'], heave['ci_lo'], heave['ci_hi'])}, so end-of-quarter "
        f"heaves do not drive it. Fouls to give are not modeled, and the arms differ "
        f"in them: in 2023-24 the opponent committed {f_t['mean_opp_personal_fouls']:.2f} "
        f"personal fouls per window when the first shot came at 32+ seconds and "
        f"{f_h['mean_opp_personal_fouls']:.2f} otherwise. Both checks are in "
        f"`output/window_sensitivity.csv` and `output/fouls_to_give.csv`.\n")

    efg_rows = "\n".join(
        f"| {r['bucket']}–{r['bucket'] + 3}s | {r['efg']:.3f} | {r['n']:,} |"
        for r in efg.iter_rows(named=True)
    )

    excl = "excludes" if (boot["ci_lo"] > 0 or boot["ci_hi"] < 0) else "includes"

    restricted = ""
    rpath = OUT / "bootstrap_restricted.csv"
    if rpath.exists():
        r = pl.read_csv(rpath).row(0, named=True)
        rn = pl.read_csv(OUT / "bootstrap_net_restricted.csv").row(0, named=True)
        r_excl = "excludes" if (r["ci_lo"] > 0 or r["ci_hi"] < 0) else "includes"
        rn_excl = "excludes" if (rn["ci_lo"] > 0 or rn["ci_hi"] < 0) else "includes"
        restricted = (
            f"\n### Sensitivity: narrowing the selection gap\n\n"
            f"Restricting to team-periods whose first shot came between 20 and 45 "
            f"seconds (so both groups had the ball at broadly similar times), the "
            f"own-points gap is **{r['estimate']:+.3f}** "
            f"(95% CI [{r['ci_lo']:+.3f}, {r['ci_hi']:+.3f}], {r_excl} zero) and the "
            f"net gap is **{rn['estimate']:+.3f}** "
            f"(95% CI [{rn['ci_lo']:+.3f}, {rn['ci_hi']:+.3f}], {rn_excl} zero; "
            f"n = {r['n_treated']:,} vs {r['n_control']:,}).\n\n"
            f"Both gaps shrink under the restriction, which is what you would "
            f"expect if part of the headline gap is selection rather than strategy. "
            + ("The own-points advantage survives, and so does the net advantage, "
               f"though at {rn['estimate'] / r['estimate']:.0%} of the own-points "
               "size: the extra possession is real, and the opponent's reply claws "
               "back part of its value.\n"
               if rn_excl == "excludes" else
               "The own-points advantage survives; the net advantage narrows to the "
               "edge of what one season of data can distinguish from zero. That "
               "asymmetry is itself informative: the extra possession is real, but "
               "the opponent's reply claws back much of its value.\n")
            + "\n" + window_text
        )

    # Possession-level decision-team results (05_possession_analysis.py,
    # built source: the one every season uses, so section 4 and section 6
    # show the same 2023-24 numbers)
    possession = ""
    dpath = OUT / "built" / "decision_summary.csv"
    if dpath.exists():
        ds = pl.read_csv(dpath)
        db = pl.read_csv(OUT / "built" / "bootstrap_decision_quick_vs_full_clock.csv").row(0, named=True)
        da = pl.read_csv(OUT / "bootstrap_decision_quick_vs_full_clock.csv").row(0, named=True)
        pv = pl.read_csv(OUT / "built" / "proxy_vs_possession.csv").row(0, named=True)
        dw = pl.read_csv(OUT / "built" / "decision_windows.csv").filter(
            pl.col("behavior") == "full_clock")
        min_len = int((dw["start_secs"] - dw["end_secs"]).min())
        by = {r["behavior"]: r for r in ds.iter_rows(named=True)}
        q, nm, hd = by["quick"], by["normal"], by["full_clock"]
        total = q["n"] + nm["n"] + hd["n"]
        rec = (pl.read_csv(OUT / "possession_source_reconciliation.csv")
               .filter((pl.col("league") == "nba") & (pl.col("season") == "2023-24"))
               .row(0, named=True))
        possession = f"""
### 4. Possession-level design: the team with the ball at 40 seconds

The proxy limitation is closed with real possessions (pbpstats rows with
start and end times, built for every season by `python/07_build_possessions.py`
and checked against the bulk archive, which covers {rec['games_archive']:,} of
{rec['games_harvested']:,} games of 2023-24). At the 40-second mark of every
Q1–Q3, one team has the ball. {total:,} such possessions, split by when they
ended:

| Choice | n | Share | Net pts from 40s | Later possessions | ended in TO |
|---|---|---|---|---|---|
| **Quick** (ends with ≥28s left) | {q['n']:,} | **{q['n'] / total:.1%}** | **{q['mean_net']:+.2f}** | {q['mean_later_poss']:.2f} | {q['to_share']:.1%} |
| Normal (16–27s) | {nm['n']:,} | {nm['n'] / total:.1%} | {nm['mean_net']:+.2f} | {nm['mean_later_poss']:.2f} | {nm['to_share']:.1%} |
| Full clock (ends with ≤15s left) | {hd['n']:,} | {hd['n'] / total:.1%} | {hd['mean_net']:+.2f} | {hd['mean_later_poss']:.2f} | {hd['to_share']:.1%} |

The third arm was called "hold" until November 28, 2026. It is not a hold
for the last shot. A possession already live at 40 seconds has a fresh shot
clock that runs out at about 16 seconds, so it reaches 15 seconds only through
a shot-clock reset (an offensive rebound, a foul, a kicked ball); the shortest
one lasted {min_len} seconds. The {hd['n']} cases are possessions that used the
full shot clock and got a reset. The real hold decision belongs to the team
that gets the ball after the mark, and section 7 measures it.

1. Teams with the ball at 40 seconds end the possession by the 28-second mark
   {q['n'] / total:.0%} of the time.
2. **The mechanism is measured directly**: quick teams average
   {q['mean_later_poss']:.2f} further possessions after the mark against
   {hd['mean_later_poss']:.2f} for the full-clock group (a possession counts
   if it produced a shot, a free-throw trip, or a turnover).
3. Quick minus full clock on net points from the mark:
   **{db['estimate']:+.2f} [{db['ci_lo']:+.2f}, {db['ci_hi']:+.2f}]**, with
   {db['n_control']} full-clock possessions. This compares shooting early with
   using the whole shot clock plus a reset, not with holding for the last shot.
   (The bulk archive's version of the same table gives
   {da['estimate']:+.2f} [{da['ci_lo']:+.2f}, {da['ci_hi']:+.2f}], the value in the
   correction note; the two sources differ only in how they draw a period's
   last possession, `python/08_reconcile_possessions.py`.)

The first-shot proxy, scored against these possessions: it flags
{pv['quick_correctly_flagged']:.0%} of quick possessions but leaves unflagged
only {pv['full_clock_correctly_unflagged']:.0%} of full-clock ones.
"""

    # the closing statement follows the intervals, not a fixed text
    net_settled = False
    if rpath.exists():
        net_settled = rn["ci_lo"] > 0 or rn["ci_hi"] < 0
    pooled_ok = pooled_nr["ci_lo"] > 0
    closing = (
        "On net points, in the comparable sample, the gap is smaller but its "
        "interval excludes zero"
        + (", and pooled over three NBA seasons (section 6) it stays above zero" if pooled_ok
           else "")
        if net_settled else
        "On net points, in the comparable sample, one season of data cannot "
        "distinguish the gap from zero")
    cost_clause = (
        "the early shot is slightly worse than an ordinary shot (section 3), a "
        "small cost next to the extra possession"
        if cost_excl and c23["diff"] < 0 and abs(cnba["points_per_shot_diff"]) < abs(pooled_nr["estimate"])
        else "the early shot's quality cost is measured in section 3")

    return f"""{MARKER}

Based on **{n_games:,} games** of 2023-24 play-by-play (sections 1-5; section 6
adds two more NBA seasons and three WNBA seasons, and section 7 uses all six).
Every number is generated by `python/03_findings.py` from `output/`, not typed
by hand.

Three clock rules appear below, and each table names the one it uses. The
glossary's 2-for-1 is a shot with about 25 to 36 seconds left. Sections 1 to 3
split team-periods by whether the first shot of the final minute came with 32
or more seconds left. Section 4 calls a possession "quick" when the team with
the ball at the 40-second mark ends it with 28 or more seconds left. Section 7
studies the team that gets the ball with 25 to 38 seconds left.

### 1. Teams really do hunt the 2-for-1

Of the {t['team_periods_n'] + h['team_periods_n']:,} team-periods with a shot in the
final 60 seconds of Q1–Q3, **{share:.0%}** took their first shot with 32 or more
seconds left.

The share alone is weak evidence, because a team that has the ball early in the
window has more time in which to shoot. The strong evidence is a **local spike
exactly at the threshold**:

| First shot at | Mean team-periods per second |
|---|---|
| 22–30s (the wait) | {trough:.0f} |
| **31–33s (the threshold)** | **{spike:.0f}** |
| 36–40s (earlier in the window) | {after:.0f} |

Teams bunch at 31–33 seconds **{spike / after:.2f}× more** than at 36–40 seconds,
even though a first shot can come from more possessions in the earlier band, so
it should be higher if nothing special happened at 32. That discontinuity is the
behavior itself, visible in the raw counts rather than assumed: coaches are
running this play deliberately. See `figures/fig1_first_shot_timing.png`.

### 2. An early first shot is associated with more points, on both sides of the ball

| | First shot 32-60s | First shot under 32s |
|---|---|---|
| Team-periods | {t['team_periods_n']:,} | {h['team_periods_n']:,} |
| Mean points in window | **{t['mean_points']:.3f}** | **{h['mean_points']:.3f}** |
| Mean opponent points | **{t['mean_opp_points']:.3f}** | **{h['mean_opp_points']:.3f}** |
| Mean **net** points | **{t['mean_net']:+.3f}** | **{h['mean_net']:+.3f}** |
| Mean field-goal attempts | **{t['mean_fga']:.2f}** | **{h['mean_fga']:.2f}** |
| Effective FG% | **{t['mean_efg']:.3f}** | **{h['mean_efg']:.3f}** |

These arms are not "2-for-1" and "hold". {t_40:.0%} of the first-shot-32-60s
team-periods took that shot with 40 or more seconds left, before any 2-for-1
choice exists, and {h_20:.0%} of the under-32s team-periods first shot with
under 20 seconds left ({h_5:.0%} with under 5), mostly because they got the ball
late. So the raw gaps below compare having the ball early with getting it late.

Own-points difference: **{boot['estimate']:+.3f}** per team-period
(95% bootstrap CI [{boot['ci_lo']:+.3f}, {boot['ci_hi']:+.3f}], {excl} zero,
{int(boot['reps']):,} resamples).

**Why net matters:** the case for holding the ball is that it denies the
opponent a reply, so an outcome that only counts a team's own points misses
half the trade. On net points the raw gap is **{boot_net['estimate']:+.3f}**
(95% CI [{boot_net['ci_lo']:+.3f}, {boot_net['ci_hi']:+.3f}]). Read the
sensitivity analysis below before taking either raw gap at face value.

The mechanism is visible in the FGA row: roughly
**{t['mean_fga'] - h['mean_fga']:+.2f} extra shots** per window. That is the extra
possession, showing up where it should.
{restricted}
### 3. The early shot's quality cost is small, not zero

The standard objection to the 2-for-1 is that you rush a worse shot to create
the extra possession.

| Seconds left | Effective FG% | Attempts |
|---|---|---|
{efg_rows}

{cost_text}

The worst shot is the buzzer-beater: **eFG% {late_efg:.3f}** in the last four
seconds, and that heave gets taken either way. So the 2-for-1 trades a slightly
worse shot for an extra possession; it does not trade a good shot for a bad one.
{possession}
### 5. What this does not establish

The treatment is not randomly assigned, and the biggest confound is possession
timing: a team that does not get the ball until 20 seconds remain *cannot* run a
2-for-1, and is not comparable to one that had it at 40 seconds. Some of the gap is
therefore selection: teams with the ball earlier were more likely to have just
gotten a stop, and may be in transition against an unset defense.

The restricted comparison narrows that gap but does not close it, and the
placebo split in section 2 says some selection remains. The supported
statement is: **teams that shoot early score more in the window, the extra
possession is real and measurable, and {cost_clause}. {closing}.** That is an
association. Score margin, team quality, and how the possession started are
not held fixed here; section 7 conditions on start time and start type (live
ball or dead ball) for the hold decision.
{seasons_section()}
{hold_section()}"""


def _ci(est: float, lo: float, hi: float, digits: int = 2) -> str:
    return f"{est:+.{digits}f} [{lo:+.{digits}f}, {hi:+.{digits}f}]"


def _excl(lo: float, hi: float) -> bool:
    return lo > 0 or hi < 0


def seasons_section() -> str:
    """Section 6, from 09_seasons.py, 08_reconcile_possessions.py and
    10_check_sources.py outputs."""
    spath = OUT / "seasons_summary.csv"
    if not spath.exists():
        return ""
    s = pl.read_csv(spath)
    pooled = pl.read_csv(OUT / "seasons_pooled.csv")
    src = pl.read_csv(OUT / "source_check.csv")
    rec = pl.read_csv(OUT / "possession_source_reconciliation.csv")

    def pool(league: str, q: str) -> dict:
        return pooled.filter((pl.col("league") == league)
                             & (pl.col("quantity") == q)).row(0, named=True)

    rows = []
    for r in s.iter_rows(named=True):
        restricted = (_ci(r["net_gap_restricted"], r["net_gap_restricted_lo"],
                          r["net_gap_restricted_hi"])
                      if r["net_gap_restricted"] is not None else "not computed")
        rows.append(
            f"| {r['league'].upper()} {r['season']} | {r['games']:,} | "
            f"{r['proxy_2for1_share']:.1%} | {r['spike_ratio']:.2f} | "
            f"{r['quick_share']:.1%} | {r['full_clock_n']} | {restricted} | "
            f"{_ci(r['quick_minus_full_clock'], r['quick_minus_full_clock_lo'], r['quick_minus_full_clock_hi'])} |")
    table = "\n".join(rows)

    prow = []
    for lg in ("nba", "wnba"):
        cells = []
        for q in ("own", "net", "net_restricted", "decision_quick_minus_full_clock"):
            p = pool(lg, q)
            cells.append(_ci(p["estimate"], p["ci_lo"], p["ci_hi"]))
        prow.append(f"| {pool(lg, 'own')['seasons']} | " + " | ".join(cells) + " |")
    ptable = "\n".join(prow)

    nba, wnba = s.filter(pl.col("league") == "nba"), s.filter(pl.col("league") == "wnba")
    first, last = nba.row(0, named=True), nba.row(-1, named=True)
    qmin, qmax = nba["quick_share"].min(), nba["quick_share"].max()
    rising = bool((nba["quick_share"].diff().drop_nulls() > 0).all())
    spike_falling = bool((nba["spike_ratio"].diff().drop_nulls() < 0).all())
    nr, nd = pool("nba", "net_restricted"), pool("nba", "decision_quick_minus_full_clock")
    wr, wd = pool("wnba", "net_restricted"), pool("wnba", "decision_quick_minus_full_clock")
    w_spike_max = wnba["spike_ratio"].max()

    archive_games = int(src["games_from_archive"].sum())
    ac = pl.read_csv(OUT / "archive_check.csv")
    ac_tp, ac_diff = int(ac["team_periods"].sum()), int(ac["team_periods_differ"].sum())
    ac_text = (f"all {ac_tp:,} team-periods matched" if ac_diff == 0 else
               f"{ac_diff:,} of {ac_tp:,} team-periods differed")
    agree_lo, agree_hi = src["agree_share"].min(), src["agree_share"].max()
    rmin = rec["behavior_agree"].min()
    agree_text = ("agrees on every decision period both sources classify"
                  if rmin == 1.0 else f"agrees on {rmin:.2%} or more of decision periods")

    nba_trend = (
        f"**The quick rate is not still rising** ({qmin:.1%} to {qmax:.1%} across "
        f"the three seasons)." if not rising else
        f"The quick rate rose every season ({qmin:.1%} to {qmax:.1%}).")
    spike = (
        f" The 31-33s spike went from {first['spike_ratio']:.2f}× to "
        f"{last['spike_ratio']:.2f}× the 36-40s rate. The study computes no "
        f"interval for that ratio, so the drop does not establish that the "
        f"bunching is fading." if spike_falling else
        f" The 31-33s spike ran {first['spike_ratio']:.2f}× to "
        f"{last['spike_ratio']:.2f}× the 36-40s rate.")
    nba_net = (
        f"Pooled over three seasons, the restricted-sample net gap is "
        f"**{_ci(nr['estimate'], nr['ci_lo'], nr['ci_hi'], 3)}**, which "
        + ("excludes zero. Section 2's window checks still apply: it is an "
           "association that narrows selection, not the effect of the choice."
           if nr["ci_lo"] > 0 else "still includes zero."))
    wnba_designs = (
        f"**The two WNBA comparisons disagree.** Quick minus full clock for the "
        f"team with the ball at 40 seconds is {_ci(wd['estimate'], wd['ci_lo'], wd['ci_hi'])} "
        f"net points ({wd['n_control']} full-clock possessions pooled); the shot-timing "
        f"comparison restricted to first shots at 20-45s is "
        f"{_ci(wr['estimate'], wr['ci_lo'], wr['ci_hi'])}. They answer different "
        f"questions, and neither compares shooting early with holding for the "
        f"last shot (section 7 does), so the WNBA reading stays open."
        if _excl(wd["ci_lo"], wd["ci_hi"]) != _excl(wr["ci_lo"], wr["ci_hi"])
        else
        f"Both WNBA comparisons point the same way: quick minus full clock "
        f"{_ci(wd['estimate'], wd['ci_lo'], wd['ci_hi'])}, restricted shot-timing "
        f"{_ci(wr['estimate'], wr['ci_lo'], wr['ci_hi'])}.")

    return f"""
### 6. Three seasons, two leagues

The study now covers NBA {nba.row(0, named=True)['season']} to {last['season']} and
WNBA {wnba.row(0, named=True)['season']} to {wnba.row(-1, named=True)['season']},
every regular-season game, with the same definitions. The WNBA plays 10-minute
quarters but the same 24-second shot clock, so the 60-second window and
32-second threshold carry over unchanged. Possessions for every season come
from the pbpstats library (`python/07_build_possessions.py`), checked against
the bulk archive on the seasons it covers (`python/08_reconcile_possessions.py`:
the quick/normal/full-clock call {agree_text}).

| League-season | Games | First shot ≥ 32s | 31-33s spike | Quick share | Full clock | Restricted net gap [95% CI] | Quick minus full clock, net [95% CI] |
|---|---|---|---|---|---|---|---|
{table}

Pooled within each league (bootstrap 95% CIs; R reproduces every estimate
exactly and every interval endpoint within 10% of the interval's width,
`python/04_reconcile.py --pooled`):

| Seasons | Own-points gap | Net gap | Restricted net gap | Quick minus full clock, net |
|---|---|---|---|---|
{ptable}

1. **NBA.** {nba_trend}{spike}
2. **NBA, the open question from one season.** {nba_net} Quick minus full
   clock for the team with the ball at 40 seconds pools to
   **{_ci(nd['estimate'], nd['ci_lo'], nd['ci_hi'])}** net points over
   {nd['n_control']} full-clock possessions.
3. **WNBA.** Teams go quick less often than in the NBA
   ({wnba['quick_share'].min():.1%} to {wnba['quick_share'].max():.1%}) and do not
   bunch at the threshold at all (the 31-33s spike never exceeds
   {w_spike_max:.2f}× the 36-40s rate).
4. {wnba_designs}

**Data sources for the added seasons.** stats.nba.com began timing out
partway through the NBA 2024-25 harvest, so {archive_games:,} games came from
the V3 archive instead (`python/01b_import_v3_archive.py`; on the
{int(ac['games_compared'].sum()):,} games both sources had, {ac_text} in the window table). Every
season's window points were then checked against an independent feed, the
NBA's liveData play-by-play: they agree on {agree_lo:.2%} to {agree_hi:.2%} of
team-periods (`python/10_check_sources.py`).
"""


def hold_section() -> str:
    """Section 7: hold for the last shot, from 13_hold_decision.py (design
    pre-specified in docs/design.md)."""
    counts = pl.read_csv(OUT / "hold_decision_counts.csv")
    est = pl.read_csv(OUT / "hold_decision_estimates.csv")
    cells = pl.read_csv(OUT / "hold_decision_cells.csv")

    def e(league: str, season: str, rule: str, estimator: str) -> dict:
        return est.filter((pl.col("league") == league) & (pl.col("season") == season)
                          & (pl.col("rule") == rule)
                          & (pl.col("estimator") == estimator)).row(0, named=True)

    def name(r: dict) -> str:
        return (f"{r['league'].upper()} {r['season']}" if r["season"] != "pooled"
                else f"{r['league'].upper()} pooled")

    count_rows = "\n".join(
        f"| {name(r)} | {r['possessions']:,} | {r['hold']:,} ({r['hold_share']:.1%}) | "
        f"{r['early']:,} | {r['neither']:,} | {r['live_share']:.0%} |"
        for r in counts.iter_rows(named=True))
    est_rows = []
    for r in counts.iter_rows(named=True):
        raw, st = e(r["league"], r["season"], "primary", "raw"), e(r["league"], r["season"], "primary", "stratified")
        alt = e(r["league"], r["season"], "within_8s", "stratified")
        est_rows.append(
            f"| {name(r)} | {_ci(raw['estimate'], raw['ci_lo'], raw['ci_hi'])} | "
            f"{_ci(st['estimate'], st['ci_lo'], st['ci_hi'])} | {st['holds_dropped']} | "
            f"{_ci(alt['estimate'], alt['ci_lo'], alt['ci_hi'])} |")
    est_table = "\n".join(est_rows)
    nc = cells.filter((pl.col("league") == "nba") & (pl.col("season") == "pooled"))
    cell_rows = "\n".join(
        f"| {r['band']} s | {r['start_type']} | {r['n_hold']:,} | {r['n_early']:,} | "
        f"{r['mean_net_hold']:+.2f} | {r['mean_net_early']:+.2f} |"
        for r in nc.iter_rows(named=True))

    nraw, nst = e("nba", "pooled", "primary", "raw"), e("nba", "pooled", "primary", "stratified")
    wst = e("wnba", "pooled", "primary", "stratified")
    nba_c = counts.filter(pl.col("league") == "nba")
    first = counts.row(0, named=True)
    big = nc.sort("n_hold", descending=True).row(0, named=True)
    big_share = big["n_hold"] / nc["n_hold"].sum()
    seasons_st = est.filter((pl.col("league") == "nba") & (pl.col("season") != "pooled")
                            & (pl.col("rule") == "primary")
                            & (pl.col("estimator") == "stratified"))
    signs_differ = (seasons_st["ci_lo"] > 0).any() and (seasons_st["ci_hi"] < 0).any()

    verdict = (
        "once the start of the possession is held fixed, this data does not show "
        "that shooting early beats it" if nst["ci_lo"] <= 0 else
        "even with the start of the possession held fixed, shooting early does "
        "better in this data, as an association, not a controlled effect")

    def reading(r: dict) -> str:
        if r["ci_lo"] > 0:
            return "favors shooting early"
        if r["ci_hi"] < 0:
            return "favors holding"
        return "is not distinguishable from zero in this data"

    # the post hoc check: the pooled NBA estimate without the biggest hold cell
    ph = e("nba", "pooled", "primary", POST_HOC_NAME)
    big_by = (cells.filter((pl.col("league") == "nba") & (pl.col("season") != "pooled")
                           & (pl.col("band") == big["band"])
                           & (pl.col("start_type") == big["start_type"]))
              .sort("season"))
    by_n = big_by["n_early"].to_list()
    by_text = (", ".join(f"{n:,}" for n in by_n[:-1]) + f", and {by_n[-1]:,}"
               if len(by_n) > 2 else " and ".join(f"{n:,}" for n in by_n))
    dropped_in = [r["season"] for r in big_by.iter_rows(named=True) if r["n_early"] < MIN_ARM]
    sign_flip = (nst["estimate"] < 0) != (ph["estimate"] < 0)
    s_fav = {r["season"]: reading(r) for r in seasons_st.iter_rows(named=True)}
    season_note = ""
    if signs_differ and len(dropped_in) == 1:
        d = dropped_in[0]
        others = [s for s, v in s_fav.items() if s != d and v == "favors holding"]
        if s_fav.get(d) == "favors shooting early" and others:
            season_note = (
                f" The seasons that disagree split on that cell too: {d}, the season "
                f"that favors shooting early, leaves it out (only {big_by.filter(pl.col('season') == d)['n_early'][0]:,} "
                f"possessions shot early, under the {MIN_ARM}-possession minimum), while "
                f"{' and '.join(others)}, which "
                f"{'favors' if len(others) == 1 else 'favor'} holding, "
                f"{'keeps' if len(others) == 1 else 'keep'} it.")
    if sign_flip and not _excl(nst["ci_lo"], nst["ci_hi"]):
        cell_text = (
            f"That one cell sets the sign of the pooled NBA estimate. Without it (a post "
            f"hoc check, made after the results above were known and not part of "
            f"`docs/design.md`), the pooled estimate is "
            f"**{_ci(ph['estimate'], ph['ci_lo'], ph['ci_hi'])}** "
            f"(`output/hold_decision_estimates.csv`, estimator `{POST_HOC_NAME}`).{season_note}"
            f" The supported reading: holding for the last shot is a common choice, "
            f"and this data cannot say whether it costs points.")
    else:
        cell_text = (
            f"Without that cell (a post hoc check, not part of `docs/design.md`), the "
            f"pooled estimate is {_ci(ph['estimate'], ph['ci_lo'], ph['ci_hi'])}."
            f"{season_note} The supported reading: holding for the last shot is a "
            f"common choice, and {verdict}.")

    return f"""
### 7. Hold for the last shot: the team that gets the ball after the mark

The real hold decision belongs to a team that gets the ball with about 25 to
38 seconds left, too late for a clean 2-for-1: hold for the last shot, or play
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

Holds are common. In {first['league'].upper()} {first['season']}, {first['hold']:,} of
{first['possessions']:,} such possessions ended with 5 seconds or less left:

| League-season | Possessions | Hold | Shoot early | Neither | Live-ball start |
|---|---|---|---|---|---|
{count_rows}

Teams choose the arm, and the arms start differently. A possession that starts
at 34 to 38 seconds cannot reach 5 seconds left without a shot-clock reset, so
holds pile up in the early start bands; and a live-ball start (a defensive
rebound or a steal) invites a quick shot. The headline estimate therefore
compares holds with early shots inside the same start band (25-27, 28-30,
31-33, 34-38 seconds) and start type, weighting each cell by its holds. Score
margin, lineups, and team quality are not held fixed.

| Shoot early minus hold, net points | Raw [95% CI] | Same start band and type [95% CI] | Holds left out | Same, secondary rule [95% CI] |
|---|---|---|---|---|
{est_table}

The secondary rule calls a possession "shoot early" when it ends within 8
seconds of its start. "Holds left out" are holds in cells with fewer than 10
possessions in either arm.

What it finds. The raw comparison favors shooting early in the NBA
({_ci(nraw['estimate'], nraw['ci_lo'], nraw['ci_hi'])} pooled), but much of that is how the
possession started. Inside the same start band and start type, the pooled NBA
estimate is **{_ci(nst['estimate'], nst['ci_lo'], nst['ci_hi'])}**, which
{reading(nst)}; the pooled WNBA estimate is
**{_ci(wst['estimate'], wst['ci_lo'], wst['ci_hi'])}**, which {reading(wst)}.
{'The NBA seasons do not agree with each other: at least one season favors shooting early and at least one favors holding. ' if signs_differ else ''}The comparison is thin where holds are common. The cells, NBA pooled:

| Start | Start type | Holds | Shot early | Net, hold | Net, shot early |
|---|---|---|---|---|---|
{cell_rows}

{big_share:.0%} of NBA holds come from {big['start_type']}-ball starts at
{big['band']} seconds, where only {big['n_early']:,} possessions shot early
({by_text} by season), so the stratified estimate leans on a small comparison
group. {cell_text}
"""


def correction_note() -> str:
    """The 2026-10-19 correction, from 11_correction.py's table."""
    path = OUT / "correction_2026-10-19.csv"
    if not path.exists():
        return ""
    c = {r["quantity"]: r for r in pl.read_csv(path).iter_rows(named=True)}

    def pair(q: str, digits: int = 3) -> str:
        o, n = c[q], (c[q + "_lo"], c[q + "_hi"])
        return (f"{o['published']:+.{digits}f} [{n[0]['published']:+.{digits}f}, "
                f"{n[1]['published']:+.{digits}f}] → **{o['corrected']:+.{digits}f} "
                f"[{n[0]['corrected']:+.{digits}f}, {n[1]['corrected']:+.{digits}f}]**")

    changed = int(c["team_periods_points_changed"]["corrected"])
    total = int(c["team_periods"]["corrected"])
    changed2 = int(c["second_pass_points_changed"]["corrected"])
    total2 = int(c["second_pass_team_periods"]["corrected"])
    heads = ["own_gap", "net_gap", "net_gap_restricted", "quick_minus_full_clock"]
    direction = ("Every estimate moved in the 2-for-1's favor." if
                 all(c[q]["change"] > 0 for q in heads) else
                 "The estimates moved in both directions.")
    rl, rh = c["net_gap_restricted_lo"], c["net_gap_restricted_hi"]
    was_excl = _excl(rl["published"], rh["published"])
    now_excl = _excl(rl["corrected"], rh["corrected"])
    if now_excl and not was_excl:
        zero = ("The restricted net gap's interval now excludes zero, which reverses "
                "the earlier conclusion that one season could not distinguish it "
                "from zero.")
    elif was_excl and not now_excl:
        zero = ("The restricted net gap's interval now includes zero, which reverses "
                "the earlier conclusion that it excluded zero.")
    else:
        zero = "No interval changed sides of zero."
    return f"""
> **Correction, October 19, 2026.** The 2023-24 window points were computed
> with events in action-number order. The feed inserts late events with a high
> action number but an early clock, and those carried the period-end score back
> to the start of the window, so {changed:,} of {total:,} team-periods
> ({changed / total:.0%}) had wrong window points. An independent feed (the
> NBA's liveData play-by-play) exposed it; events are now in game-clock order,
> and every season is checked against that feed. {direction}
> Published → corrected (95% CI):
>
> - Own-points gap: {pair('own_gap')}
> - Net-points gap: {pair('net_gap')}
> - Restricted net gap: {pair('net_gap_restricted')}
> - Quick minus full clock (decision team; published as "quick minus hold"): {pair('quick_minus_full_clock', 2)}
>
> {zero} The
> same change sorts each table before bootstrapping, since the published
> intervals came from a row order that changed between runs.
>
> A second pass the same day fixed how scores are read from the feed: only
> made shots and free throws set the score, each only for the scoring team,
> and the score never falls (Instant Replay rows carried stale scores, and
> free throws at one clock reading could arrive out of order). It changed
> {changed2} of {total2:,} team-periods across all six league-seasons
> ({changed2 / total2:.2%}); the figures above include it. Full table:
> `output/correction_2026-10-19.csv`.
"""


def build_regions() -> dict[str, str]:
    """Owned regions outside the Findings section, keyed by marker name.

    Same discipline as build(): prose is fixed here, every number is computed.
    """
    windows = pl.read_csv(OUT / "team_period_windows.csv")
    n_games = windows["gameId"].n_unique()

    team = pl.read_csv(OUT / "team_2for1.csv").sort(
        ["rate", "teamTricode"], descending=[True, False])
    top = team.row(0, named=True)
    bot = team.row(-1, named=True)
    league = team["tfo"].sum() / team["windows"].sum()
    top_city = TEAM_CITY.get(top["teamTricode"], top["teamTricode"])
    bot_city = TEAM_CITY.get(bot["teamTricode"], bot["teamTricode"])

    quarter = pl.read_csv(OUT / "quarter_2for1.csv").sort("period")
    q_rates = " / ".join(f"{r:.1%}" for r in quarter["rate"])
    ordering_holds = all(
        r["own_tfo"] > r["own_hold"] and r["net_tfo"] > r["net_hold"]
        for r in quarter.iter_rows(named=True))
    ordering = ("with the payoff ordering intact in each" if ordering_holds
                else "though the payoff ordering flips in at least one")

    pv = pl.read_csv(OUT / "built" / "proxy_vs_possession.csv").row(0, named=True)

    s = pl.read_csv(OUT / "seasons_summary.csv")
    listed = "; ".join(f"{r['league'].upper()} {r['season']} ({r['games']:,})"
                       for r in s.iter_rows(named=True))
    coverage = f"""
**Coverage:** every regular-season game of six league-seasons, {int(s['games'].sum()):,}
games in all: {listed}. Sections 1-5 of the findings are NBA 2023-24
({n_games:,} games); sections 6 and 7 use all six.
"""

    proxy = (f"it flags {pv['quick_correctly_flagged']:.0%} of\n"
             f"   true quick attempts, but only "
             f"{pv['full_clock_correctly_unflagged']:.0%} of full-clock possessions")

    extension = f"""
`python/06_team_quarter.py` (gated, wired into `run_checks.sh`) joins the
committed window table back to team identities and asks who hunts the
2-for-1 ({top_city} {top['rate']:.0%} to {bot_city} {bot['rate']:.0%}; league {league:.1%})
and whether the quarter matters (it barely does: {q_rates}
across Q1-Q3, {ordering}). Outputs:
`output/team_2for1.csv`, `output/quarter_2for1.csv`.
"""
    return {"coverage": coverage, "proxy": proxy, "extension": extension,
            "correction": correction_note()}


def regenerate(text: str) -> str:
    """The whole README with every owned region rebuilt from output/."""
    for name, body in build_regions().items():
        pattern = re.compile(
            rf"<!-- gen:{name} -->.*?<!-- /gen:{name} -->", re.S)
        if not pattern.search(text):
            raise SystemExit(f"README.md is missing the gen:{name} markers")
        text = pattern.sub(
            lambda _m: f"<!-- gen:{name} -->{body}<!-- /gen:{name} -->",
            text, count=1)
    head = text.split(MARKER)[0].rstrip()
    return head + "\n\n" + build()


def main(argv: list[str]) -> int:
    current = README.read_text()
    if "--check" in argv:
        plain = strip_abbr(current)
        if plain != regenerate(plain):
            print("Committed README analysis numbers differ from what "
                  "output/ supports. Fix: python python/03_findings.py, "
                  "then glossary.py --sync.")
            print("PLAYBYPLAY FINDINGS CHECK FAILED")
            return 1
        print("PLAYBYPLAY FINDINGS CHECK PASSED (coverage, proxy, "
              "extension, and Findings all regenerate from output/)")
        return 0
    README.write_text(regenerate(current))
    print(f"Updated generated regions + Findings in {README}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
