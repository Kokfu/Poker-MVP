import numpy as np

from coach.recent_badge_calibration import measure


def test_badge_calibration_reproduces_unambiguous_stationarity_and_change():
    rng = np.random.default_rng(123)
    stationary = measure(rng, 180, 1.0, 0.0, 0.0, 0, 30)
    changed = measure(rng, 180, 1.0, 0.0, 1.0, 50, 30)
    no_chances = measure(rng, 180, 0.0, 0.0, 1.0, 50, 30)

    assert stationary["eligible_percent"] == changed["eligible_percent"] == 100
    assert stationary["flagged_percent"] == 0
    assert changed["flagged_percent"] == 100
    assert no_chances["eligible_percent"] == no_chances["flagged_percent"] == 0
