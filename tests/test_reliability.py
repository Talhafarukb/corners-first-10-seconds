"""Tests for the resampling in stage 4."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from reliability import compare, draw_matches, interval, resampled_rates  # noqa: E402


def fake(shots_by_match, group="Outswinger"):
    """Build corners from {match_id: [1, 0, ...]}."""
    return pd.DataFrame([{"match_id": m, "delivery_type": group, "has_shot": s}
                         for m, shots in shots_by_match.items() for s in shots])


def test_every_draw_has_the_same_number_of_matches():
    assert (draw_matches(147, draws=50).sum(axis=1) == 147).all()


def test_no_variation_gives_a_zero_width_interval():
    data = fake({m: [1, 0] for m in range(20)})
    rates = resampled_rates(data, draw_matches(20, 200), np.arange(20), "has_shot")
    assert list(interval(rates)) == [50, 50]


def test_whole_matches_are_drawn_together():
    # Corners that all agree inside a match must give a wider interval than mixed ones
    alike = fake({m: [m % 2] * 10 for m in range(40)})
    mixed = fake({m: [0, 1] * 5 if m % 4 else [0, 0, 1, 1, 1, 0, 0, 0, 1, 1] for m in range(40)})
    picks, ids = draw_matches(40, 2000), np.arange(40)
    width = [np.ptp(interval(resampled_rates(d, picks, ids, "has_shot"))) for d in (alike, mixed)]
    assert width[0] > 25 > width[1]


def test_verdicts():
    ids, picks = np.arange(30), draw_matches(30, 2000)
    high = fake({m: [1, 1, 1, m % 2] for m in ids})
    low = fake({m: [0, 0, 0, m % 2] for m in ids}, "Inswinger")
    args = ("delivery_type", "Outswinger", "Inswinger", "has_shot", picks, ids)
    assert compare(pd.concat([high, low]), *args)["verdict"] == "clear"
    assert compare(pd.concat([high, high.assign(delivery_type="Inswinger")]), *args)["verdict"] == "not clear"
    assert compare(pd.concat([high, low.head(49)]), *args)["verdict"] == "too small"
