import numpy as np
import pandas as pd

from wattif.decide import choose, scale

Q = {"cq05": 90.0, "cq10": 92.0, "cq25": 96.0, "cq50": 100.0, "cq75": 104.0, "cq90": 108.0, "cq95": 110.0}


def _day():
    return pd.DataFrame([Q])


def test_p75_buys_more_when_short_costs_more():
    rng = np.random.default_rng(0)
    demand = rng.normal(100, 5, (2000, 1))
    spread = rng.normal(0, 50, (2000, 1))
    even = choose(_day(), demand, spread)["wattif_p75"][0]
    short_costly = choose(_day(), demand, scale(spread, 3.0, 1.0))["wattif_p75"][0]
    assert abs(even - 100) < 3
    assert short_costly > even + 1
    assert 90 <= short_costly <= 110


def test_expected_cost_lands_on_an_edge():
    rng = np.random.default_rng(1)
    demand = rng.normal(100, 5, (2000, 1))
    spread = rng.normal(5, 50, (2000, 1))  # mean spread above zero: expected cost falls as Q rises
    assert choose(_day(), demand, spread)["wattif_expected"][0] == 110.0


def test_scale():
    assert list(scale(np.array([-2.0, 4.0]), 1.5, 0.5)) == [-1.0, 6.0]
