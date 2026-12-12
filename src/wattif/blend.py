"""WattIf's forecast mixed with NESO's, for the 09:00 decision. Plan and result: docs/blend.md.

Works on WattIf's calibrated forecast (backtest.parquet, or live.forecast for tomorrow) and `neso_0900`,
NESO's forecast as Elexon showed it by 09:00 on D-1. The range, the 1,000 days and the purchase then go
through the same code as WattIf alone.
"""
import copy
from pathlib import Path

import numpy as np
import pandas as pd

from .backtest import QCOLS, calibrate
from .decide import choose
from .ingest.fetch import DATA
from .simulate import CQ, Simulator, spread_history

KEY = ["settlement_date", "settlement_period"]
START = "2024-06"  # first month with three months of forecast-weather misses to set the mix
TEST_START = "2024-09-01"  # three more months, for the range
OUT = DATA / "processed" / "blend.parquet"
DOC = Path("docs/blend.md")


def blend_weight(y: np.ndarray, wattif: np.ndarray, neso: np.ndarray) -> float:
    """WattIf's share (0 to 1) with the lowest average error."""
    shares = np.linspace(0, 1, 41)
    return float(shares[np.argmin([np.mean(np.abs(y - (w * wattif + (1 - w) * neso)) / y) for w in shares])])


def known_by(month: pd.Period) -> str:
    """The first day whose demand is not yet known at the month's first decision."""
    return str((month.start_time - pd.Timedelta(days=1)).date())


def with_neso(wattif: pd.DataFrame, t: pd.DataFrame) -> pd.DataFrame:
    """WattIf's forecast rows with NESO's 09:00 forecast beside them, emptied on days where any of it is missing."""
    f = wattif.drop(columns="neso_0900", errors="ignore").merge(t[[*KEY, "neso_0900"]], on=KEY, how="left", validate="1:1")
    whole = f.neso_0900.notna().groupby(f.settlement_date).transform("all")
    return f.assign(neso_0900=f.neso_0900.where(whole))


def share_for(month: pd.Period, past: pd.DataFrame) -> float:
    k = past[(past.settlement_date < known_by(month)) & past.neso_0900.notna() & past.y.notna()]
    return blend_weight(k.y.to_numpy(), k.cq50.to_numpy(), k.neso_0900.to_numpy())


def mix(f: pd.DataFrame, share: float, real: np.ndarray | None = None) -> pd.DataFrame:
    """Raw blended quantiles: WattIf's range moved onto the mixed middle.

    `real` is WattIf's middle under the real weather forecast. A what-if then moves the blend by WattIf's
    full change, since NESO's forecast cannot react to weather that was never forecast.
    """
    real = f.cq50.to_numpy() if real is None else real
    middle = (share * real + (1 - share) * f.neso_0900.to_numpy()) * f.cq50.to_numpy() / real
    return f.assign(**{q: f[c].to_numpy() * middle / f.cq50.to_numpy() for q, c in zip(QCOLS, CQ)})


def history(bt: pd.DataFrame, t: pd.DataFrame) -> pd.DataFrame:
    """Every past forecast mixed as it would have been that morning. Raw quantiles; days without NESO left out."""
    past = with_neso(bt[bt.weather == "forecast"], t)
    month = pd.to_datetime(past.settlement_date).dt.to_period("M")
    out = []
    for m in pd.period_range(START, month.max(), freq="M"):
        share = share_for(m, past)
        out.append(mix(past[(month == m) & past.neso_0900.notna()], share).assign(share=share))
    return pd.concat(out, ignore_index=True)


def correct(hist: pd.DataFrame, new: pd.DataFrame) -> pd.DataFrame:
    """`new` with its range corrected from the blend's own last 90 days (backtest.calibrate's method)."""
    tag = lambda f, name: f.drop(columns=CQ).assign(weather=name)  # calibrate reads its history from "near_perfect"
    both = calibrate(pd.concat([tag(hist, "near_perfect"), tag(new, "forecast")], ignore_index=True))
    return both[both.weather == "forecast"].reset_index(drop=True)


def forecast(alone: pd.DataFrame, t: pd.DataFrame, bt: pd.DataFrame, hist: pd.DataFrame, date: str,
             real: np.ndarray | None = None) -> pd.DataFrame | None:
    """The blended forecast for `date` from WattIf's own (live.forecast). None if NESO's is missing."""
    new = with_neso(alone, t)
    if new.neso_0900.isna().any():
        return None
    share = share_for(pd.Timestamp(date).to_period("M"), with_neso(bt[bt.weather == "forecast"], t))
    return correct(hist[hist.settlement_date < date], mix(new, share, real).assign(share=share))


def simulator(sim: Simulator, hist: pd.DataFrame, t: pd.DataFrame) -> Simulator:
    """`sim` with the blend's forecasts, and prices drawn by the size of the blend's own misses."""
    sim = copy.copy(sim)
    sim.bt = correct(hist, hist)
    sim.hist = spread_history(sim.bt.assign(weather="near_perfect"), t)
    return sim


def run(bt: pd.DataFrame, t: pd.DataFrame) -> pd.DataFrame:
    """One row per half-hour since TEST_START, as the live run would have decided it. National MW."""
    alone = Simulator(bt, t)
    blended = simulator(alone, history(bt, t), t)
    has_neso = set(blended.bt.settlement_date)
    out = []
    for date in alone.bt.settlement_date.unique():
        if date < TEST_START:
            continue
        day, demand, spread = (blended if date in has_neso else alone).day(date)
        out.append(day.assign(buy=choose(day, demand, spread)["wattif_p75"], blended=date in has_neso))
    return pd.concat(out, ignore_index=True)


def main() -> None:
    t = pd.read_parquet(DATA / "processed" / "halfhourly.parquet")
    r = run(pd.read_parquet(DATA / "processed" / "backtest.parquet"), t)
    r[[*KEY, "y", *CQ, "share", "buy", "blended"]].to_parquet(OUT, index=False)
    print(f"wrote {OUT}: {r.settlement_date.nunique()} days")


if __name__ == "__main__":
    main()
