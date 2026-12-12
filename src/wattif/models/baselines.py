"""The three point forecasts WattIf must beat or match (pitfall P10). All in MW."""
import pandas as pd


def baselines(f: pd.DataFrame) -> pd.DataFrame:
    """f is the output of features.build."""
    return pd.DataFrame({
        "last_week": f["last_week"],
        "avg_4_weeks": f["avg_4_weeks"],
        # The final version. The one public by 09:00 on D-1 is `neso_0900` (see blend.py).
        "neso": f["neso_forecast"],
    }, index=f.index)
