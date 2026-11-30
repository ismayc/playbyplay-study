"""Verify the R and Python play-by-play analyses agree.

Same discipline as ../jersey-height-study: two independent implementations of
the same definitions, compared row-by-row, with a non-zero exit on mismatch so
this can gate a commit.

This check is not ceremonial here. The Python implementation originally sorted
events by actionNumber as TEXT ("100" before "2"), scrambling the score
forward-fill and corrupting every window score — the class of bug an
independent second implementation surfaces immediately.

Bootstraps cannot match draw for draw across languages, so point estimates
and group sizes must match exactly (1e-9) and each interval endpoint must
match within CI_REL_TOL (10%) of the Python interval's width. Until
2026-11-28 intervals only had to overlap, which a large disagreement passes.

Run:  python python/04_reconcile.py                          NBA 2023-24
      python python/04_reconcile.py --league wnba --season 2025
      python python/04_reconcile.py --all                    every league-season
      python python/04_reconcile.py --all --pooled --decision --hold --sensitivity --teams
          also: pooled per league (09 vs R/09_pooled.R), the decision-team
          design (05 --source built vs R/05_possession_analysis.R), the hold
          design (13 vs R/13_hold_decision.R), and the review checks
          (14 vs R/14_sensitivity.R)
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))
import seasons  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output"

TOL = 1e-9
CI_REL_TOL = 0.10   # interval endpoints: within 10% of the Python interval width


def endpoints_ok(py_lo: float, py_hi: float, r_lo: float, r_hi: float) -> tuple[bool, float]:
    """Both endpoints within CI_REL_TOL of the Python width; returns the
    larger gap as a share of that width."""
    width = py_hi - py_lo
    worst = max(abs(py_lo - r_lo), abs(py_hi - r_hi)) / width if width > 0 else float("inf")
    return worst <= CI_REL_TOL, worst

# (python file, r file, join keys, numeric columns to compare)
TABLES = [
    ("team_period_windows.csv", "team_period_windows_r.csv",
     ["gameId", "period", "location"],
     ["first_fga_sec", "n_fga", "fgm", "fg3m", "points", "opp_points", "net", "efg"]),
    ("two_for_one_summary.csv", "two_for_one_summary_r.csv",
     ["two_for_one"],
     ["team_periods_n", "mean_points", "mean_opp_points", "mean_net",
      "mean_fga", "mean_efg"]),
    ("first_shot_timing.csv", "first_shot_timing_r.csv", ["bucket"], ["n"]),
    ("efg_by_seconds_left.csv", "efg_by_seconds_left_r.csv", ["bucket"], ["n", "efg"]),
]

# Bootstraps use different RNGs per language: estimates exact, endpoints within
# CI_REL_TOL of the Python width.
BOOTSTRAPS = [
    ("bootstrap_points_diff.csv", "bootstrap_points_diff_r.csv"),
    ("bootstrap_net_diff.csv", "bootstrap_net_diff_r.csv"),
    ("bootstrap_restricted.csv", "bootstrap_restricted_r.csv"),
    ("bootstrap_net_restricted.csv", "bootstrap_net_restricted_r.csv"),
]


def compare_table(py_name: str, r_name: str, keys: list[str],
                  cols: list[str]) -> tuple[bool, str]:
    py = pl.read_csv(OUT / py_name)
    r = pl.read_csv(OUT / r_name)
    # Booleans serialize as true/TRUE etc. across languages; normalize keys.
    for k in keys:
        if py[k].dtype == pl.Boolean or r[k].dtype == pl.Boolean:
            py = py.with_columns(pl.col(k).cast(pl.Boolean))
            r = r.with_columns(pl.col(k).cast(pl.Boolean))
    merged = py.join(r, on=keys, how="full", suffix="_r", coalesce=True)
    if merged.height != py.height or py.height != r.height:
        return False, f"row counts differ: py={py.height} r={r.height} joined={merged.height}"
    worst = 0.0
    for c in cols:
        d = (merged[c] - merged[f"{c}_r"]).abs().max()
        if d is None:
            return False, f"column {c}: null diff (missing values on one side)"
        worst = max(worst, d)
    ok = worst <= TOL
    return ok, f"{py.height} rows, max abs diff {worst:.2e}"


def compare_bootstrap(py_name: str, r_name: str) -> tuple[bool, str]:
    have_py, have_r = (OUT / py_name).exists(), (OUT / r_name).exists()
    if not have_py and not have_r:
        # both languages skip the restricted sensitivity when a group has
        # 30 or fewer team-periods; agreeing to skip it is still agreement
        return True, "not computed by either (a group has <= 30 team-periods)"
    if have_py != have_r:
        return False, f"only {'python' if have_py else 'R'} wrote it"
    py = pl.read_csv(OUT / py_name).row(0, named=True)
    r = pl.read_csv(OUT / r_name).row(0, named=True)
    close, gap = endpoints_ok(py["ci_lo"], py["ci_hi"], r["ci_lo"], r["ci_hi"])
    same_n = (py["n_treated"] == r["n_treated"]) and (py["n_control"] == r["n_control"])
    same_est = abs(py["estimate"] - r["estimate"]) <= TOL
    ok = close and same_n and same_est
    return ok, (f"py {py['estimate']:+.3f} [{py['ci_lo']:+.3f},{py['ci_hi']:+.3f}] | "
                f"r {r['estimate']:+.3f} [{r['ci_lo']:+.3f},{r['ci_hi']:+.3f}] | "
                f"endpoint gap {gap:.1%} of width"
                + ("" if same_n else " | group sizes differ")
                + ("" if same_est else " | estimates differ"))


def main() -> int:
    global OUT
    ap = argparse.ArgumentParser()
    seasons.add_args(ap)
    ap.add_argument("--all", action="store_true",
                    help="reconcile every league-season in seasons.SEASONS")
    ap.add_argument("--pooled", action="store_true",
                    help="also compare the pooled per-league bootstraps "
                         "(09_seasons.py vs R/09_pooled.R)")
    ap.add_argument("--decision", action="store_true",
                    help="also compare the decision-team design, built source "
                         "(05 vs R/05_possession_analysis.R)")
    ap.add_argument("--hold", action="store_true",
                    help="also compare the hold design (13 vs R/13_hold_decision.R)")
    ap.add_argument("--teams", action="store_true",
                    help="also compare the NBA 2023-24 team and quarter tables "
                         "(06 vs R/06_team_quarter.R)")
    ap.add_argument("--sensitivity", action="store_true",
                    help="also compare the review checks (14 vs R/14_sensitivity.R)")
    args = ap.parse_args()
    targets = seasons.SEASONS if args.all else [(args.league, args.season)]

    all_ok = True
    if args.pooled:
        all_ok &= reconcile_pooled()
        print()
    if args.decision:
        all_ok &= reconcile_decision(targets)
        print()
    if args.hold:
        all_ok &= reconcile_hold()
        print()
    if args.sensitivity:
        all_ok &= reconcile_sensitivity()
        print()
    if args.teams:
        root = seasons.ROOT / "output"
        print(f"=== teams and quarters, NBA 2023-24 (to {TOL:g})")
        for name, keys, cols in [
                ("team_2for1", ["teamTricode"], ["windows", "tfo", "rate", "own_pts", "net_pts"]),
                ("quarter_2for1", ["period"], ["windows", "rate", "own_tfo", "own_hold",
                                               "net_tfo", "net_hold"])]:
            ok, msg = _tables_match(pl.read_csv(root / f"{name}.csv"),
                                    pl.read_csv(root / f"{name}_r.csv"), keys, cols)
            all_ok &= ok
            print(f"  {'PASS' if ok else 'FAIL'}  {name:16s} {msg}")
        print()
    for league, season in targets:
        OUT = seasons.out_dir(league, season)
        if not (OUT / "team_period_windows.csv").exists():
            # loud, not skipped: --all must cover every season it names
            print(f"FAIL  {seasons.label(league, season)}: no outputs in {OUT}")
            all_ok = False
            continue
        print(f"=== {seasons.label(league, season)}")
        all_ok &= reconcile_one()
        print()

    print("ALL CHECKS PASS" if all_ok else "MISMATCHES FOUND")
    return 0 if all_ok else 1


def reconcile_pooled() -> bool:
    """Pooled window bootstraps: Python vs R, by league and quantity."""
    root = seasons.ROOT / "output"
    py = pl.read_csv(root / "seasons_pooled.csv")
    r = pl.read_csv(root / "seasons_pooled_r.csv")
    merged = py.join(r, on=["league", "quantity"], how="full", suffix="_r", coalesce=True)
    print(f"=== pooled per league (estimates exact; endpoints within "
          f"{CI_REL_TOL:.0%} of the Python width)")
    if merged.height != py.height or py.height != r.height:
        print(f"  FAIL  row counts differ: py={py.height} r={r.height}")
        return False
    ok_all = True
    for row in merged.iter_rows(named=True):
        close, gap = endpoints_ok(row["ci_lo"], row["ci_hi"], row["ci_lo_r"], row["ci_hi_r"])
        same_n = (row["n_treated"] == row["n_treated_r"]
                  and row["n_control"] == row["n_control_r"])
        same_est = abs(row["estimate"] - row["estimate_r"]) <= TOL
        ok = close and same_n and same_est
        ok_all &= ok
        print(f"  {'PASS' if ok else 'FAIL'}  {row['league']:4s} {row['quantity']:31s} "
              f"py {row['estimate']:+.3f} [{row['ci_lo']:+.3f},{row['ci_hi']:+.3f}] | "
              f"r {row['estimate_r']:+.3f} [{row['ci_lo_r']:+.3f},{row['ci_hi_r']:+.3f}] "
              f"gap {gap:.1%}" + ("" if same_n else " | group sizes differ"))
    return ok_all


def _tables_match(py: pl.DataFrame, r: pl.DataFrame, keys: list[str],
                  exact_cols: list[str]) -> tuple[bool, str]:
    """Join on keys; every numeric column in exact_cols within TOL, every
    other shared column equal."""
    if py.height != r.height:
        return False, f"row counts differ: py={py.height} r={r.height}"
    # R writes whole-number doubles as integers: compare numeric keys as floats
    for k in keys:
        if py[k].dtype.is_numeric() or r[k].dtype.is_numeric():
            py = py.with_columns(pl.col(k).cast(pl.Float64))
            r = r.with_columns(pl.col(k).cast(pl.Float64))
    m = py.join(r, on=keys, how="inner", suffix="_r", nulls_equal=True)
    if m.height != py.height:
        return False, f"keys differ: {py.height} rows, {m.height} joined"
    worst = 0.0
    for c in exact_cols:
        a, b = m[c].cast(pl.Float64), m[f"{c}_r"].cast(pl.Float64)
        if not (a.is_null() == b.is_null()).all():
            return False, f"column {c}: missing on one side"
        d = (a - b).abs().max()
        worst = max(worst, float(d) if d is not None else 0.0)
    for c in py.columns:
        if c in keys or c in exact_cols or f"{c}_r" not in m.columns:
            continue
        if not (m[c].cast(pl.String) == m[f"{c}_r"].cast(pl.String)).fill_null(True).all():
            return False, f"column {c} differs"
    return worst <= TOL, f"{py.height} rows, max abs diff {worst:.2e}"


def _intervals_match(py: pl.DataFrame, r: pl.DataFrame, keys: list[str],
                     est: str, lo: str, hi: str, counts: list[str], label) -> bool:
    m = py.join(r, on=keys, how="full", suffix="_r", coalesce=True)
    if m.height != py.height or py.height != r.height:
        print(f"  FAIL  row counts differ: py={py.height} r={r.height}")
        return False
    ok_all = True
    for row in m.iter_rows(named=True):
        close, gap = endpoints_ok(row[lo], row[hi], row[f"{lo}_r"], row[f"{hi}_r"])
        same_est = abs(row[est] - row[f"{est}_r"]) <= TOL
        same_n = all(row[c] == row[f"{c}_r"] for c in counts)
        ok = close and same_est and same_n
        ok_all &= ok
        print(f"  {'PASS' if ok else 'FAIL'}  {label(row):48s} py {row[est]:+.3f} "
              f"[{row[lo]:+.3f},{row[hi]:+.3f}] | r {row[f'{est}_r']:+.3f} "
              f"[{row[f'{lo}_r']:+.3f},{row[f'{hi}_r']:+.3f}] gap {gap:.1%}"
              + ("" if same_n else " | counts differ") + ("" if same_est else " | estimates differ"))
    return ok_all


def reconcile_decision(targets) -> bool:
    """05 --source built vs R/05_possession_analysis.R, per league-season."""
    print(f"=== decision-team design, built source (tables to {TOL:g}; endpoints within "
          f"{CI_REL_TOL:.0%} of the Python width)")
    ok_all = True
    for league, season in targets:
        d = seasons.out_dir(league, season) / "built"
        lab = seasons.label(league, season)
        for name, keys, cols in [
                ("decision_windows", ["game_id", "PERIOD"],
                 ["start_secs", "end_secs", "n_later_poss", "net"]),
                ("decision_summary", ["behavior"],
                 ["n", "mean_net", "mean_later_poss", "mean_release", "to_share"]),
                ("proxy_vs_possession", ["quantity"],
                 ["quick_correctly_flagged", "full_clock_correctly_unflagged",
                  "n_quick", "n_full_clock"])]:
            ok, msg = _tables_match(pl.read_csv(d / f"{name}.csv"),
                                    pl.read_csv(d / f"{name}_r.csv", null_values="NA"), keys, cols)
            ok_all &= ok
            print(f"  {'PASS' if ok else 'FAIL'}  {lab:12s} {name:24s} {msg}")
        py = pl.read_csv(d / "bootstrap_decision_quick_vs_full_clock.csv")
        r = pl.read_csv(d / "bootstrap_decision_quick_vs_full_clock_r.csv")
        ok_all &= _intervals_match(py, r, ["quantity"], "estimate", "ci_lo", "ci_hi",
                                   ["n_treated", "n_control"],
                                   lambda row, lab=lab: f"{lab} quick minus full clock")
    return ok_all


def reconcile_hold() -> bool:
    """13_hold_decision.py vs R/13_hold_decision.R."""
    root = seasons.ROOT / "output"
    print(f"=== hold design (tables to {TOL:g}; endpoints within {CI_REL_TOL:.0%} "
          f"of the Python width)")
    ok_all = True
    for league, season in seasons.SEASONS:
        d = seasons.out_dir(league, season)
        ok, msg = _tables_match(pl.read_csv(d / "hold_possessions.csv"),
                                pl.read_csv(d / "hold_possessions_r.csv", null_values="NA"),
                                ["game_id", "period", "team_id", "start_secs", "end_secs"],
                                ["net"])
        ok_all &= ok
        print(f"  {'PASS' if ok else 'FAIL'}  {seasons.label(league, season):12s} "
              f"hold_possessions         {msg}")
    for name, keys, cols in [
            ("hold_decision_counts", ["league", "season"],
             ["possessions", "early", "hold", "neither", "early_alt", "live_share",
              "hold_share"]),
            ("hold_decision_cells", ["league", "season", "band", "start_type"],
             ["n_early", "n_hold", "n_neither", "mean_net_early", "mean_net_hold"])]:
        ok, msg = _tables_match(pl.read_csv(root / f"{name}.csv"),
                                pl.read_csv(root / f"{name}_r.csv", null_values="NA"), keys, cols)
        ok_all &= ok
        print(f"  {'PASS' if ok else 'FAIL'}  {name:37s} {msg}")
    ok_all &= _intervals_match(
        pl.read_csv(root / "hold_decision_estimates.csv"),
        pl.read_csv(root / "hold_decision_estimates_r.csv"),
        ["league", "season", "rule", "estimator"], "estimate", "ci_lo", "ci_hi",
        ["n_early", "n_hold", "games", "holds_dropped"],
        lambda row: f"{row['league']} {row['season']} {row['rule']} {row['estimator']}")
    return ok_all


def reconcile_sensitivity() -> bool:
    """14_sensitivity.py vs R/14_sensitivity.R."""
    root = seasons.ROOT / "output"
    print(f"=== review checks (estimates and counts exact; endpoints within "
          f"{CI_REL_TOL:.0%} of the Python width)")
    ok_all = _intervals_match(
        pl.read_csv(root / "efg_cost.csv"), pl.read_csv(root / "efg_cost_r.csv"),
        ["group"], "diff", "ci_lo", "ci_hi", ["n_28_35", "n_36_59"],
        lambda row: f"{row['group']} eFG 28-35 minus 36-59")
    ok_all &= _intervals_match(
        pl.read_csv(root / "window_sensitivity.csv"),
        pl.read_csv(root / "window_sensitivity_r.csv"),
        ["group", "spec"], "estimate", "ci_lo", "ci_hi", ["n_treated", "n_control"],
        lambda row: f"{row['group']} {row['spec']}")
    ok, msg = _tables_match(pl.read_csv(root / "fouls_to_give.csv"),
                            pl.read_csv(root / "fouls_to_give_r.csv"), ["group", "arm"],
                            ["team_periods", "mean_opp_personal_fouls", "share_with_any"])
    ok_all &= ok
    print(f"  {'PASS' if ok else 'FAIL'}  fouls_to_give {msg}")
    ok, msg = _tables_match(pl.read_csv(root / "team_rate_test.csv"),
                            pl.read_csv(root / "team_rate_test_r.csv"), ["group"],
                            ["teams", "windows", "mean_windows", "league_rate", "rate_max",
                             "rate_min", "rate_range", "chi_square", "df", "p_value"])
    ok_all &= ok
    print(f"  {'PASS' if ok else 'FAIL'}  team_rate_test {msg}")
    return ok_all


def reconcile_one() -> bool:
    print(f"Reconciling R and Python implementations (tolerance {TOL:g})\n")
    all_ok = True

    for py_name, r_name, keys, cols in TABLES:
        ok, msg = compare_table(py_name, r_name, keys, cols)
        all_ok &= ok
        print(f"  {'PASS' if ok else 'FAIL'}  {py_name:32s} {msg}")

    print(f"\nBootstraps (different RNGs; estimates exact, endpoints within "
          f"{CI_REL_TOL:.0%} of the Python width):")
    for py_name, r_name in BOOTSTRAPS:
        ok, msg = compare_bootstrap(py_name, r_name)
        all_ok &= ok
        print(f"  {'PASS' if ok else 'FAIL'}  {py_name:32s} {msg}")
    return all_ok


if __name__ == "__main__":
    sys.exit(main())
