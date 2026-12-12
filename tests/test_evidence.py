import numpy as np
import pandas as pd
import pytest

from wattif import evidence as E


def test_luck_with_prices_lowers_cost_not_error():
    """The reason error leads: when prices run short on average, over-buying is 'cheaper' though it misses by more."""
    r = pd.DataFrame({"y": 1000.0, "spread": [10.0, -4.0] * 50})
    good, extra = pd.Series(1000.0, index=r.index), pd.Series(1100.0, index=r.index)
    assert E.error(r, extra).mean() > E.error(r, good).mean()
    assert E.cost(r, extra).sum() < E.cost(r, good).sum()


def test_yearly_range():
    dates = pd.Series(pd.date_range("2024-01-01", periods=364).astype(str))
    lo, hi = E.yearly_range(pd.Series(2.0, index=dates.index), dates)
    assert lo == hi == pytest.approx(730)  # the same every week: no uncertainty
    noisy = pd.Series(np.random.default_rng(1).normal(0, 10, 364))
    lo, hi = E.yearly_range(noisy, dates)
    assert lo < E.yearly(noisy, dates) < hi
