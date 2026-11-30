"""Hold for the last shot, or shoot early? The possession-start design.

Pre-specified in docs/design.md (written November 28, 2026, before any
outcome comparison for this design was computed). Read that file first: it
says why the earlier decision-team "hold" arm (05_possession_analysis.py)
was an artifact and fixes every rule used here.

Sample : Q1-Q3 possessions (data/possessions/<tag>.parquet) that START with
         25 to 38 seconds left, both teams, every league-season.
Arms   : hold        the possession ends with 5 s or less left
         shoot early the possession ends with 20 s or more left
                     (secondary rule, a sensitivity row: ends within 8 s of
                     its start)
Outcome: net points for the team with the ball, possession start to the end
         of the period, from the V3 running score (study score rules).
Cells  : start band (25-27, 28-30, 31-33, 34-38) x start type (live ball:
         the team with the ball has a rebound or a steal in the start
         second; dead ball otherwise).
Estimates: raw difference; stratified difference (cells with at least
         MIN_ARM in each arm, weighted by holds). Positive favors shooting
         early. Game-clustered bootstrap, 4,000 resamples. One post hoc
         row (NBA pooled, primary rule): the stratified estimate without
         the dead-ball 25-27 s cell (POST_HOC_DROP below).

R/13_hold_decision.R repeats all of it independently; 04_reconcile.py --hold
compares the two.

Outputs: <season out>/hold_possessions.csv        one row per possession
         output/hold_decision_counts.csv          arm counts per league-season
         output/hold_decision_cells.csv           per-cell means
         output/hold_decision_estimates.csv       raw and stratified, with CIs

Run: python python/13_hold_decision.py [--check]
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))
import seasons  # noqa: E402

ROOT = seasons.ROOT
OUT = ROOT / "output"

START_LO, START_HI = 25.0, 38.0
HOLD_END = 5.0
EARLY_END = 20.0
EARLY_WITHIN = 8.0          # secondary rule: ends within 8 s of its start
BANDS = [(25, 27, "25-27"), (28, 30, "28-30"), (31, 33, "31-33"), (34, 38, "34-38")]
MIN_ARM = 10
REPS = 4000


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


def clock_secs() -> pl.Expr:
    mins = pl.col("clock").str.extract(r"PT(\d+)M", 1).cast(pl.Float64)
    secs = pl.col("clock").str.extract(r"M([\d.]+)S", 1).cast(pl.Float64)
    return mins * 60 + secs


def events(league: str, season: str) -> pl.DataFrame:
    """Q1-Q3 V3 events in game-clock order with running scores (same score
    rules as 02_analysis.prepare_events), plus the fields the start type
    needs."""
    scoring = pl.col("actionType").str.strip_chars().is_in(["Made Shot", "Free Throw"])

    def stamp(side: str, column: str) -> pl.Expr:
        keep = scoring & (pl.col("location") == side) & (pl.col(column) != "")
        return pl.when(keep).then(pl.col(column)).cast(pl.Float64, strict=False)

    return (pl.scan_parquet(seasons.raw_files(league, season))
            .select("gameId", "actionNumber", "clock", "period", "actionType",
                    "description", "teamId", "location", "scoreHome", "scoreAway")
            .with_columns(game_id=pl.col("gameId").cast(pl.Int64),
                          period=pl.col("period").cast(pl.Int64),
                          actionNumber=pl.col("actionNumber").cast(pl.Int64),
                          secs_left=clock_secs(),
                          team_id=pl.col("teamId").cast(pl.Int64, strict=False),
                          score_h=stamp("h", "scoreHome"),
                          score_a=stamp("v", "scoreAway"))
            .sort(["game_id", "period", "secs_left", "actionNumber"],
                  descending=[False, False, True, False], nulls_last=True)
            .with_columns(score_h=pl.col("score_h").fill_null(0.0).cum_max().over("game_id"),
                          score_a=pl.col("score_a").fill_null(0.0).cum_max().over("game_id"))
            .filter(pl.col("secs_left").is_not_null() & pl.col("period").is_in([1, 2, 3]))
            .collect())


def band_expr() -> pl.Expr:
    e = pl.lit(None, dtype=pl.String)
    for lo, hi, name in reversed(BANDS):
        e = pl.when(pl.col("start_secs").is_between(lo, hi)).then(pl.lit(name)).otherwise(e)
    return e


def possessions(league: str, season: str) -> pl.DataFrame:
    poss = (pl.read_parquet(seasons.possessions_file(league, season))
            .filter(pl.col("PERIOD").is_in([1, 2, 3])
                    & pl.col("start_secs").is_between(START_LO, START_HI))
            .select("game_id", period="PERIOD", start_secs="start_secs",
                    end_secs="end_secs", team_id="offense_team_id"))
    ev = events(league, season)

    side = (ev.filter(pl.col("location").is_in(["h", "v"]) & (pl.col("team_id") > 0))
            .select("game_id", "team_id", "location").unique())

    # live ball: the team with the ball has a rebound or a steal in the start second
    takes = (ev.filter((pl.col("actionType") == "Rebound")
                       | pl.col("description").str.contains("STEAL"))
             .select("game_id", "period", "team_id",
                     start_secs=pl.col("secs_left").floor())
             .unique().with_columns(live=pl.lit(True)))

    # score at the start: last event with at least start_secs left
    starts = poss.select("game_id", "period", "start_secs").unique()
    at_start = (starts.join(ev.select("game_id", "period", "secs_left", "actionNumber",
                                      "score_h", "score_a"),
                            on=["game_id", "period"])
                .filter(pl.col("secs_left") >= pl.col("start_secs"))
                .sort(["game_id", "period", "start_secs", "secs_left", "actionNumber"],
                      descending=[False, False, False, True, False])
                .group_by("game_id", "period", "start_secs", maintain_order=True)
                .agg(h0=pl.col("score_h").last(), a0=pl.col("score_a").last()))
    at_end = (ev.group_by("game_id", "period", maintain_order=True)
              .agg(h1=pl.col("score_h").last(), a1=pl.col("score_a").last()))

    out = (poss.join(side, on=["game_id", "team_id"], how="left")
           .join(takes, on=["game_id", "period", "team_id", "start_secs"], how="left")
           .join(at_start, on=["game_id", "period", "start_secs"], how="left")
           .join(at_end, on=["game_id", "period"], how="left")
           .with_columns(
               start_type=pl.when(pl.col("live")).then(pl.lit("live")).otherwise(pl.lit("dead")),
               band=band_expr(),
               h_net=(pl.col("h1") - pl.col("h0")) - (pl.col("a1") - pl.col("a0")))
           .with_columns(
               net=pl.when(pl.col("location") == "h").then(pl.col("h_net"))
               .otherwise(-pl.col("h_net")),
               arm=pl.when(pl.col("end_secs") <= HOLD_END).then(pl.lit("hold"))
               .when(pl.col("end_secs") >= EARLY_END).then(pl.lit("early"))
               .otherwise(pl.lit("neither")),
               arm_alt=pl.when(pl.col("end_secs") <= HOLD_END).then(pl.lit("hold"))
               .when(pl.col("start_secs") - pl.col("end_secs") <= EARLY_WITHIN)
               .then(pl.lit("early")).otherwise(pl.lit("neither")))
           .select("game_id", "period", "team_id", "location", "start_secs", "end_secs",
                   "band", "start_type", "arm", "arm_alt", "net")
           .sort(["game_id", "period", "start_secs", "team_id", "end_secs"],
                 descending=[False, False, True, False, True]))
    missing = out.filter(pl.col("location").is_null() | pl.col("net").is_null()).height
    assert missing == 0, f"{missing} possessions without a side or a score"
    return out


def cells_table(frame: pl.DataFrame, arm_col: str) -> pl.DataFrame:
    return (frame.group_by("band", "start_type")
            .agg(n_early=(pl.col(arm_col) == "early").sum(),
                 n_hold=(pl.col(arm_col) == "hold").sum(),
                 n_neither=(pl.col(arm_col) == "neither").sum(),
                 mean_net_early=pl.col("net").filter(pl.col(arm_col) == "early").mean(),
                 mean_net_hold=pl.col("net").filter(pl.col(arm_col) == "hold").mean())
            .sort("band", "start_type"))


def estimates(frame: pl.DataFrame, arm_col: str, seed: int,
              drop_cell: tuple[str, str] | None = None) -> list[dict]:
    """Raw and stratified shoot-early minus hold, game-clustered bootstrap.

    Each game is summarized as sums and counts per (cell, arm); a resample
    draws games with replacement and recombines those sums. With drop_cell
    (band, start type), that cell is also left out of the stratified
    estimate and only the stratified row is returned (the post hoc check)."""
    f = frame.filter(pl.col(arm_col).is_in(["early", "hold"]))
    cells = cells_table(frame, arm_col)
    kept = cells.filter((pl.col("n_early") >= MIN_ARM) & (pl.col("n_hold") >= MIN_ARM))
    if drop_cell is not None:
        kept = kept.filter(~((pl.col("band") == drop_cell[0])
                             & (pl.col("start_type") == drop_cell[1])))
    holds_dropped = int(cells["n_hold"].sum() - kept["n_hold"].sum())
    keys = [f"{b}|{t}" for b, t in kept.select("band", "start_type").iter_rows()]
    weights = kept["n_hold"].to_numpy().astype(float)
    weights = weights / weights.sum()

    games = f["game_id"].unique().sort()
    g_index = {g: i for i, g in enumerate(games.to_list())}
    G = len(games)
    cell_index = {k: i for i, k in enumerate(keys)}
    K = len(keys)
    # columns: [early sum, early n, hold sum, hold n] for raw, then per cell
    raw = np.zeros((G, 4))
    strat = np.zeros((G, K, 4))
    for g, band, st, arm, net in f.select("game_id", "band", "start_type",
                                          arm_col, "net").iter_rows():
        gi = g_index[g]
        j = 0 if arm == "early" else 2
        raw[gi, j] += net
        raw[gi, j + 1] += 1
        ci = cell_index.get(f"{band}|{st}")
        if ci is not None:
            strat[gi, ci, j] += net
            strat[gi, ci, j + 1] += 1

    def raw_est(m: np.ndarray) -> float:
        return m[0] / m[1] - m[2] / m[3]

    def strat_est(m: np.ndarray) -> float:
        return float(np.sum(weights * (m[:, 0] / m[:, 1] - m[:, 2] / m[:, 3])))

    rng = np.random.default_rng(seed)
    raw_boot, strat_boot, dropped = [], [], 0
    for _ in range(REPS):
        c = np.bincount(rng.integers(0, G, G), minlength=G).astype(float)
        r = c @ raw
        raw_boot.append(raw_est(r))
        s = np.tensordot(c, strat, axes=(0, 0))
        if np.any(s[:, 1] == 0) or np.any(s[:, 3] == 0):
            dropped += 1
            continue
        strat_boot.append(strat_est(s))
    full_raw, full_strat = raw.sum(axis=0), strat.sum(axis=0)
    base = {"n_early": int(full_raw[1]), "n_hold": int(full_raw[3]), "games": G}
    rows = []
    for name, est, boots, extra in [
            ("raw", raw_est(full_raw), raw_boot,
             {"cells_kept": None, "holds_dropped": 0, "reps_dropped": 0}),
            ("stratified", strat_est(full_strat), strat_boot,
             {"cells_kept": K, "holds_dropped": holds_dropped, "reps_dropped": dropped})]:
        lo, hi = np.quantile(np.array(boots), [0.025, 0.975])
        rows.append({"estimator": name, "estimate": float(est), "ci_lo": float(lo),
                     "ci_hi": float(hi), "reps": REPS, **base, **extra})
    if drop_cell is not None:
        return [{**rows[1], "estimator": POST_HOC_NAME}]
    return rows


SEEDS = {("nba", "2023-24"): 1301, ("nba", "2024-25"): 1302, ("nba", "2025-26"): 1303,
         ("wnba", "2024"): 1304, ("wnba", "2025"): 1305, ("wnba", "2026"): 1306,
         ("nba", "pooled"): 1311, ("wnba", "pooled"): 1312}

# Post hoc check, added November 29, 2026 after the pooled NBA estimate was
# known (not in docs/design.md): the pooled NBA stratified estimate without
# the dead-ball 25-27 s cell, where only 5, 10, and 12 possessions shot early
# by season. Same cells, weights, and bootstrap otherwise.
POST_HOC_DROP = ("25-27", "dead")
POST_HOC_NAME = "stratified_post_hoc_without_dead_25_27"


def main() -> int:
    per_season = {}
    for lg, ssn in seasons.SEASONS:
        frame = possessions(lg, ssn)
        emit(frame, seasons.out_dir(lg, ssn) / "hold_possessions.csv")
        per_season[(lg, ssn)] = frame.with_columns(league=pl.lit(lg), season=pl.lit(ssn))
        print(f"{seasons.label(lg, ssn)}: {frame.height:,} possessions starting at "
              f"{START_LO:.0f}-{START_HI:.0f}s")

    counts, cells, ests = [], [], []
    groups = [((lg, ssn), per_season[(lg, ssn)]) for lg, ssn in seasons.SEASONS]
    for lg in ("nba", "wnba"):
        groups.append(((lg, "pooled"),
                       pl.concat([f for (l, _), f in per_season.items() if l == lg])))
    for (lg, ssn), frame in groups:
        live = frame.filter(pl.col("start_type") == "live").height
        counts.append({"league": lg, "season": ssn, "possessions": frame.height,
                       "early": frame.filter(pl.col("arm") == "early").height,
                       "hold": frame.filter(pl.col("arm") == "hold").height,
                       "neither": frame.filter(pl.col("arm") == "neither").height,
                       "early_alt": frame.filter(pl.col("arm_alt") == "early").height,
                       "live_share": live / frame.height,
                       "hold_share": frame.filter(pl.col("arm") == "hold").height / frame.height})
        cells.append(cells_table(frame, "arm").with_columns(
            league=pl.lit(lg), season=pl.lit(ssn)))
        for rule, col, bump in [("primary", "arm", 0), ("within_8s", "arm_alt", 100)]:
            for r in estimates(frame, col, SEEDS[(lg, ssn)] + bump):
                ests.append({"league": lg, "season": ssn, "rule": rule, **r})
        if (lg, ssn) == ("nba", "pooled"):
            for r in estimates(frame, "arm", SEEDS[(lg, ssn)] + 200, drop_cell=POST_HOC_DROP):
                ests.append({"league": lg, "season": ssn, "rule": "primary", **r})

    emit(pl.DataFrame(counts), OUT / "hold_decision_counts.csv")
    emit(pl.concat(cells).select("league", "season", "band", "start_type", "n_early", "n_hold",
                                 "n_neither", "mean_net_early", "mean_net_hold"),
         OUT / "hold_decision_cells.csv")
    est = pl.DataFrame(ests)
    emit(est, OUT / "hold_decision_estimates.csv")
    if CHECK:
        print("HOLD DESIGN CHECK " + ("PASSED (every table reproduces)" if not DRIFT
              else "FAILED: " + ", ".join(DRIFT)))
        return 1 if DRIFT else 0
    with pl.Config(tbl_rows=-1, tbl_cols=-1, tbl_width_chars=200):
        print(pl.DataFrame(counts))
        print(est)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
