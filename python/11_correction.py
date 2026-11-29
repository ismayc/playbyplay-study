"""The 2026-10-19 correction to the NBA 2023-24 results: published vs corrected.

Until 2026-10-19 the score forward-fill ran in actionNumber order. The feed
inserts late events with a high actionNumber but an early clock, and those
strays carried the period-end score back to the 60-second (and 40-second)
mark, which zeroed or shrank the window points of about 15% of team-periods.
10_check_sources.py found it: the NBA liveData feed agreed with the old
window points on 84.9% of team-periods, and on 99.93% after the fix (events
in game-clock order). The same commit also sorted the window tables before
bootstrapping (the published intervals had come from a run-dependent row
order) and changed 05's "later possessions" to count possessions that used
the ball.

A second pass the same day applied three score-stamp rules found by
elam-ending-study's endgame check against liveData: stamps only from made
shots and free throws (Instant Replay rows carry stale stamps), only for the
scoring side (a free-throw row can carry the other team's next score), and a
per-team running maximum (same-instant free throws can sort out of order).
Its own rows count the team-periods it changed against the first fix, across
every league-season. The "corrected" column holds both passes.

This writes every published headline quantity next to its corrected value.
The published values are read from the last commit before the fix, so the
table stays reproducible after later commits; 03_findings.py renders the
README's correction note from it.

Output: output/correction_2026-10-19.csv
Run:    python python/11_correction.py          build
        python python/11_correction.py --check  fail if the table is stale
"""
from __future__ import annotations

import io
import subprocess
import sys
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output"
TABLE = OUT / "correction_2026-10-19.csv"
PUBLISHED_COMMIT = "9456968"   # last commit before the fix (2026-10-19)
FIRST_FIX_COMMIT = "936d282"   # the clock-order fix, before the score-stamp pass

sys.path.insert(0, str(Path(__file__).resolve().parent))
import seasons  # noqa: E402


def published(name: str) -> pl.DataFrame:
    blob = subprocess.run(["git", "-C", str(ROOT), "show",
                           f"{PUBLISHED_COMMIT}:output/{name}"],
                          capture_output=True, check=True).stdout
    return pl.read_csv(io.BytesIO(blob))


def current(name: str) -> pl.DataFrame:
    return pl.read_csv(OUT / name)


def rows() -> list[dict]:
    out = []

    def add(quantity: str, old: float, new: float) -> None:
        out.append({"quantity": quantity, "published": float(old),
                    "corrected": float(new), "change": float(new - old)})

    for name, label in [("bootstrap_points_diff.csv", "own_gap"),
                        ("bootstrap_net_diff.csv", "net_gap"),
                        ("bootstrap_restricted.csv", "own_gap_restricted"),
                        ("bootstrap_net_restricted.csv", "net_gap_restricted"),
                        ("bootstrap_decision_quick_vs_hold.csv", "quick_minus_full_clock")]:
        # the decision-team "hold" arm was renamed "full clock" on
        # 2026-11-28 (docs/design.md); the published commit has the old names
        new_name = name.replace("quick_vs_hold", "quick_vs_full_clock")
        o, n = published(name).row(0, named=True), current(new_name).row(0, named=True)
        for col, suffix in [("estimate", ""), ("ci_lo", "_lo"), ("ci_hi", "_hi")]:
            add(label + suffix, o[col], n[col])

    for flag, label in [(True, "two_for_one"), (False, "held")]:
        o = published("two_for_one_summary.csv").filter(pl.col("two_for_one") == flag).row(0, named=True)
        n = current("two_for_one_summary.csv").filter(pl.col("two_for_one") == flag).row(0, named=True)
        for col in ["mean_points", "mean_opp_points", "mean_net"]:
            add(f"{label}_{col}", o[col], n[col])

    for behavior, old in [("quick", "quick"), ("normal", "normal"), ("full_clock", "hold")]:
        o = published("decision_summary.csv").filter(pl.col("behavior") == old).row(0, named=True)
        n = current("decision_summary.csv").filter(pl.col("behavior") == behavior).row(0, named=True)
        add(f"{behavior}_mean_net", o["mean_net"], n["mean_net"])
        add(f"{behavior}_later_poss", o["mean_later_poss"], n["mean_later_poss"])

    old_w, new_w = published("team_period_windows.csv"), current("team_period_windows.csv")
    k = ["gameId", "period", "location"]
    j = old_w.join(new_w, on=k, suffix="_new")
    add("team_periods", j.height, j.height)
    add("team_periods_points_changed", 0,
        int((j["points"] != j["points_new"]).sum()))

    # Second pass, same day: the score-stamp rules, against the first fix as
    # committed (FIRST_FIX_COMMIT), across every league-season.
    total = changed = 0
    for lg, ssn in seasons.SEASONS:
        rel = (seasons.out_dir(lg, ssn) / "team_period_windows.csv").relative_to(ROOT)
        blob = subprocess.run(["git", "-C", str(ROOT), "show", f"{FIRST_FIX_COMMIT}:{rel}"],
                              capture_output=True, check=True).stdout
        a = pl.read_csv(io.BytesIO(blob)).join(pl.read_csv(ROOT / rel), on=k, suffix="_new")
        total += a.height
        changed += int((a["points"] != a["points_new"]).sum())
    add("second_pass_team_periods", total, total)
    add("second_pass_points_changed", 0, changed)
    return out


def main(argv: list[str]) -> int:
    table = pl.DataFrame(rows())
    if "--check" in argv:
        committed = pl.read_csv(TABLE)
        ok = (committed["quantity"].to_list() == table["quantity"].to_list()
              and float((committed["corrected"] - table["corrected"]).abs().max()) < 1e-12
              and float((committed["published"] - table["published"]).abs().max()) < 1e-12)
        print("CORRECTION TABLE CHECK " + ("PASSED" if ok else "FAILED")
              + f" ({table.height} quantities, published values from {PUBLISHED_COMMIT})")
        return 0 if ok else 1
    table.write_csv(TABLE)
    with pl.Config(tbl_rows=-1, float_precision=3):
        print(table)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
