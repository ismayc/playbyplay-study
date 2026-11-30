"""Checks added after the outside review of November 28, 2026 (PB-2, PB-3, PB-6).

Each was looked at after the reviewer reported values, so these are checks of
the published shot-timing comparison, not pre-specified tests (docs/design.md,
last section). R/14_sensitivity.R repeats every one independently and
04_reconcile.py --sensitivity compares the two.

1. Shot-quality cost (PB-2): eFG of every Q1-Q3 window field-goal attempt
   with 28 to 35.99 s left minus those with 36 to 59.99 s left (the 4-second
   bins of efg_by_seconds_left.csv: 28 and 32 against 36 to 56). Also as
   points per shot (2 x eFG).
2. Window sensitivity of the restricted net gap (PB-3): the published
   comparison (first shot 32-45 s vs 20-31.99 s), a donut that drops
   28-31.99 s, two placebo splits inside the 2-for-1 arm, and tighter
   windows around 32 s.
3. Heave exclusion (PB-6): the published comparison without game-periods
   that have a field-goal attempt of 35 feet or more with 3 s or less left.
4. Fouls to give (PB-6): personal fouls by the opponent in the window, per
   team-period, by arm.
5. Team rates (added November 29, 2026, post hoc): a Pearson chi-square test
   that all 30 teams share one 2-for-1 rate, NBA 2023-24.

Every interval is a game-clustered bootstrap (4,000 resamples of games):
the two teams of a game-period have exactly opposite net points, and a
game's periods share its teams.

Inputs : data/raw_pbp (events, via 02_analysis.load_events) and each
         season's output team_period_windows.csv
Outputs: output/efg_cost.csv, output/window_sensitivity.csv,
         output/fouls_to_give.csv, output/team_rate_test.csv

Run: python python/14_sensitivity.py [--check]
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import polars as pl
from scipy.stats import chi2

sys.path.insert(0, str(Path(__file__).resolve().parent))
import seasons  # noqa: E402

ROOT = seasons.ROOT
OUT = ROOT / "output"
REPS = 4000
HEAVE_FT = 35
HEAVE_SECS = 3.0


CHECK = "--check" in sys.argv
DRIFT: list[str] = []


def emit(frame: pl.DataFrame, path: Path) -> None:
    """Write the table, or with --check compare it with the committed file."""
    if not CHECK:
        frame.write_csv(path)
        return
    old = pl.read_csv(path)
    new = pl.read_csv(frame.write_csv().encode())
    same = old.columns == new.columns and old.height == new.height
    if same:
        for c in old.columns:
            if old[c].dtype.is_numeric() and new[c].dtype.is_numeric():
                d = (old[c].cast(pl.Float64) - new[c].cast(pl.Float64)).abs().max()
                same &= d is None or d <= 1e-12
            else:
                same &= old[c].cast(pl.String).equals(new[c].cast(pl.String))
    if not same:
        DRIFT.append(str(path.relative_to(ROOT)))

# (label, treated first-shot range, control first-shot range), closed-open
WINDOWS = [
    ("published 32-45 vs 20-32", (32, 45), (20, 32)),
    ("donut 32-45 vs 20-28", (32, 45), (20, 28)),
    ("placebo 36-45 vs 32-36", (36, 45), (32, 36)),
    ("placebo 40-45 vs 32-40", (40, 45), (32, 40)),
    ("tighter 32-40 vs 24-32", (32, 40), (24, 32)),
    ("tighter 32-38 vs 26-32", (32, 38), (26, 32)),
    ("tighter 32-36 vs 28-32", (32, 36), (28, 32)),
]


def _load_02():
    spec = importlib.util.spec_from_file_location("pbp02", ROOT / "python" / "02_analysis.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def in_range(col: str, lo: float, hi: float) -> pl.Expr:
    """lo <= col < hi, except that a top of 45 is inclusive, as the published
    20-45 window is (is_between(20, 45))."""
    upper = pl.col(col) <= hi if hi == 45 else pl.col(col) < hi
    return (pl.col(col) >= lo) & upper


def cluster_boot(game: np.ndarray, a_sum: np.ndarray, a_n: np.ndarray,
                 b_sum: np.ndarray, b_n: np.ndarray, seed: int) -> tuple[float, float, float]:
    """Difference of two ratio means (sum/n), resampling games."""
    games, idx = np.unique(game, return_inverse=True)
    G = len(games)
    m = np.zeros((G, 4))
    for j, v in enumerate([a_sum, a_n, b_sum, b_n]):
        m[:, j] = np.bincount(idx, weights=v, minlength=G)
    tot = m.sum(axis=0)
    est = tot[0] / tot[1] - tot[2] / tot[3]
    rng = np.random.default_rng(seed)
    boots = np.empty(REPS)
    for i in range(REPS):
        c = np.bincount(rng.integers(0, G, G), minlength=G).astype(float)
        t = c @ m
        boots[i] = t[0] / t[1] - t[2] / t[3]
    lo, hi = np.quantile(boots, [0.025, 0.975])
    return float(est), float(lo), float(hi)


def season_events(lg: str, ssn: str, mod) -> pl.DataFrame:
    ev = mod.load_events(lg, ssn)
    return ev.filter(pl.col("period").is_in([1, 2, 3]) & (pl.col("secs_left") <= 60))


def team_rate_test() -> pl.DataFrame:
    """5. Pearson chi-square test that every team has the same 2-for-1 rate
    (first shot at 32+ s), NBA 2023-24, from output/team_2for1.csv."""
    t = pl.read_csv(OUT / "team_2for1.csv")
    obs = np.column_stack([t["tfo"].to_numpy(), (t["windows"] - t["tfo"]).to_numpy()]
                          ).astype(float)
    expected = np.outer(obs.sum(axis=1), obs.sum(axis=0)) / obs.sum()
    stat = float(((obs - expected) ** 2 / expected).sum())
    df = (obs.shape[0] - 1) * (obs.shape[1] - 1)
    return pl.DataFrame([{
        "group": "nba 2023-24", "teams": t.height, "windows": int(t["windows"].sum()),
        "mean_windows": float(t["windows"].mean()),
        "league_rate": float(t["tfo"].sum() / t["windows"].sum()),
        "rate_max": float(t["rate"].max()), "rate_min": float(t["rate"].min()),
        "rate_range": float(t["rate"].max() - t["rate"].min()),
        "chi_square": stat, "df": df, "p_value": float(chi2.sf(stat, df))}])


def main() -> int:
    mod = _load_02()
    groups = {"nba 2023-24": [("nba", "2023-24")],
              "nba pooled": [ls for ls in seasons.SEASONS if ls[0] == "nba"],
              "wnba pooled": [ls for ls in seasons.SEASONS if ls[0] == "wnba"]}
    ev_by, win_by = {}, {}
    for lg, ssn in seasons.SEASONS:
        ev_by[(lg, ssn)] = season_events(lg, ssn, mod).with_columns(
            gameId=pl.col("gameId").cast(pl.Int64))
        win_by[(lg, ssn)] = pl.read_csv(seasons.out_dir(lg, ssn) / "team_period_windows.csv")
        print(f"loaded {seasons.label(lg, ssn)}")

    efg_rows, win_rows, foul_rows = [], [], []
    for gi, (name, members) in enumerate(groups.items()):
        ev = pl.concat([ev_by[m] for m in members], how="diagonal_relaxed")
        win = pl.concat([win_by[m] for m in members], how="vertical_relaxed").with_columns(
            gameId=pl.col("gameId").cast(pl.Int64))

        # 1. shot-quality cost
        shots = (ev.filter(pl.col("is_fga"))
                 .with_columns(pts=pl.col("made").cast(pl.Float64)
                               + 0.5 * (pl.col("made") & (pl.col("shot_value") == 3)).cast(pl.Float64),
                               late=in_range("secs_left", 28, 36),
                               early=in_range("secs_left", 36, 60))
                 .filter(pl.col("late") | pl.col("early"))
                 .sort("gameId", "period", "actionNumber"))
        a = shots["late"].to_numpy()
        est, lo, hi = cluster_boot(shots["gameId"].to_numpy(),
                                   np.where(a, shots["pts"].to_numpy(), 0.0), a.astype(float),
                                   np.where(~a, shots["pts"].to_numpy(), 0.0), (~a).astype(float),
                                   seed=1401 + gi)
        late, early = shots.filter(pl.col("late")), shots.filter(pl.col("early"))
        efg_rows.append({"group": name, "efg_28_35": late["pts"].mean(), "n_28_35": late.height,
                         "efg_36_59": early["pts"].mean(), "n_36_59": early.height,
                         "diff": est, "ci_lo": lo, "ci_hi": hi,
                         "points_per_shot_diff": 2 * est, "pps_ci_lo": 2 * lo,
                         "pps_ci_hi": 2 * hi, "reps": REPS})

        # 2 and 3. window sensitivity, heave exclusion
        heave = (ev.filter(pl.col("is_fga") & (pl.col("secs_left") <= HEAVE_SECS)
                           & (pl.col("shotDistance").cast(pl.Float64, strict=False) >= HEAVE_FT))
                 .select("gameId", "period").unique().with_columns(heave=pl.lit(True)))
        win = (win.join(heave, on=["gameId", "period"], how="left")
               .with_columns(heave=pl.col("heave").fill_null(False))
               .sort("gameId", "period", "location"))
        specs = [(lab, t, c, False) for lab, t, c in WINDOWS]
        specs.append(("published, heave periods dropped", (32, 45), (20, 32), True))
        for wi, (lab, t, c, drop) in enumerate(specs):
            w = win.filter(~pl.col("heave")) if drop else win
            ta = w.select(in_range("first_fga_sec", *t)).to_series().to_numpy()
            cb = w.select(in_range("first_fga_sec", *c)).to_series().to_numpy()
            net = w["net"].to_numpy().astype(float)
            est, lo, hi = cluster_boot(w["gameId"].to_numpy(), np.where(ta, net, 0.0),
                                       ta.astype(float), np.where(cb, net, 0.0),
                                       cb.astype(float), seed=1410 + 20 * gi + wi)
            win_rows.append({"group": name, "spec": lab, "estimate": est, "ci_lo": lo,
                             "ci_hi": hi, "n_treated": int(ta.sum()),
                             "n_control": int(cb.sum()), "reps": REPS})

        # 4. fouls to give: the opponent's personal fouls in the window
        fouls = (ev.filter((pl.col("actionType") == "Foul") & (pl.col("subType") == "Personal")
                           & pl.col("location").is_in(["h", "v"]))
                 .with_columns(location=pl.when(pl.col("location") == "h").then(pl.lit("v"))
                               .otherwise(pl.lit("h")))
                 .group_by("gameId", "period", "location").agg(opp_fouls=pl.len()))
        wf = (win.join(fouls, on=["gameId", "period", "location"], how="left")
              .with_columns(opp_fouls=pl.col("opp_fouls").fill_null(0)))
        for arm, flag in [("first shot 32+ s", True), ("first shot under 32 s", False)]:
            part = wf.filter(pl.col("two_for_one") == flag)
            foul_rows.append({"group": name, "arm": arm, "team_periods": part.height,
                              "mean_opp_personal_fouls": part["opp_fouls"].mean(),
                              "share_with_any": (part["opp_fouls"] > 0).mean()})

    emit(pl.DataFrame(efg_rows), OUT / "efg_cost.csv")
    emit(pl.DataFrame(win_rows), OUT / "window_sensitivity.csv")
    emit(pl.DataFrame(foul_rows), OUT / "fouls_to_give.csv")
    emit(team_rate_test(), OUT / "team_rate_test.csv")
    if CHECK:
        print("SENSITIVITY CHECK " + ("PASSED (every table reproduces)" if not DRIFT
              else "FAILED: " + ", ".join(DRIFT)))
        return 1 if DRIFT else 0
    with pl.Config(tbl_rows=-1, tbl_cols=-1, tbl_width_chars=220):
        print(pl.DataFrame(efg_rows))
        print(pl.DataFrame(win_rows))
        print(pl.DataFrame(foul_rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
