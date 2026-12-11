"""The three point forecasts WattIf must beat or match (pitfall P10). All in MW."""
import pandas as pd


def baselines(f: pd.DataFrame) -> pd.DataFrame:
    """f is the output of features.build; lags there are scaled by level, so scale them back."""
    return pd.DataFrame({
        "last_week": f["lag_7d"] * f["level"],
        "avg_4_weeks": f["base_4w"] * f["level"],
        # Published about 09:33 on D-1, after the 09:00 decision: an outside benchmark (A2).
        "neso": f["neso_forecast"],
    }, index=f.index)
