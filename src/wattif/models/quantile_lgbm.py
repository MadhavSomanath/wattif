"""One LightGBM model per quantile, predicting demand divided by its 28-day level."""
import lightgbm as lgb
import numpy as np
import pandas as pd

QUANTILES = [0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95]
PARAMS = {"learning_rate": 0.05, "num_leaves": 63, "min_data_in_leaf": 100, "feature_fraction": 0.9,
          "verbose": -1, "num_threads": 0}
ROUNDS = 400


def fit(X: pd.DataFrame, ratio: pd.Series) -> dict[float, lgb.Booster]:
    data = lgb.Dataset(X, ratio, categorical_feature=["day_of_week"], free_raw_data=False)
    return {q: lgb.train({**PARAMS, "objective": "quantile", "alpha": q}, data, ROUNDS) for q in QUANTILES}


def predict(models: dict[float, lgb.Booster], X: pd.DataFrame, level: pd.Series) -> pd.DataFrame:
    """Quantiles in MW, sorted per row so they never cross."""
    raw = np.column_stack([models[q].predict(X) for q in QUANTILES])
    raw.sort(axis=1)
    return pd.DataFrame(raw * level.to_numpy()[:, None], index=X.index, columns=[f"q{int(q * 100):02d}" for q in QUANTILES])
