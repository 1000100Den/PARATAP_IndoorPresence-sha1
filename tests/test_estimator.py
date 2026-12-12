from dataclasses import replace

import pytest

from presence.estimator import Config, estimate
from presence.scenarios import CASES
from presence.simulation import trace

A = {"A": -59, "B": -69}
B = {"A": -69, "B": -59}
RAW = Config(window=1, alpha=1)


def switches(frames, config=RAW):
    return [s.time for s in estimate(frames, config) if s.event == "switch"]


def test_median_then_ema_and_raw_gap():
    values = [-59, -61, -63, -65, -67, -69]
    frames = [(i, {"A": v, "B": -80}) for i, v in enumerate(values)]
    score = -59
    for state, med in zip(estimate(frames), [-59, -60, -61, -62, -63, -65], strict=True):
        score += 0.3 * (med - score)
        assert state.margin_db == pytest.approx(score + 80)


def test_speed_gate_rejects_only_above_limit():
    frames = [(0, A), (1, {"A": -79}), (2, A)]
    assert estimate(frames, RAW)[1].margin_db == 10
    assert estimate(frames, replace(RAW, speed=9))[1].margin_db == 10
    assert estimate(frames, replace(RAW, speed=9))[1].room == "A"
    # A is now weaker. Use unequal gaps to distinguish accepted and rejected readings.
    frames[1] = (1, {"A": -79, "B": -68})
    assert estimate(frames, RAW)[1].margin_db == 9
    assert estimate(frames, replace(RAW, speed=9))[1].margin_db == 11


def test_both_confirmation_conditions_and_dwell():
    frames = [(0, A), (1, B), (11, B), (12, B), (13, A), (14, A), (23, A), (27, A)]
    assert switches(frames) == [12, 27]
    assert switches(frames, replace(RAW, dwell=0)) == [12, 23]


def test_margin_break_resets_confirmation():
    frames = [(0, A), (1, B), (6, B), (10, {"A": -63, "B": -59}),
              (11, B), (16, B), (21, B)]
    assert switches(frames) == [21]
    assert switches(frames, replace(RAW, margin=4)) == [11]


def test_missing_receiver_and_empty_ticks():
    frames = [(0, {}), (1, A), (2, B), (3, {}), (12, {}), (13, B), (14, B)]
    states = estimate(frames, RAW)
    assert states[0].status == "unknown"
    assert switches(frames) == [14]
    assert estimate([(0, A), (30, {"B": -59})])[-1].margin_db is None


def test_away_bypasses_dwell():
    config = replace(RAW, stale=2, away=4)
    frames = [(0, A)] + [(t, B) for t in range(1, 12)] + [(15, {})]
    assert switches(frames, config) == [11]
    assert estimate(frames, config)[-1].event == "away"


def test_seed_and_partial_outage():
    case = replace(CASES["S2"], outages=(("A", 1, 3),))
    data = list(trace(case, 1))
    assert data == list(trace(case, 1))
    assert data != list(trace(case, 2))
    assert [set(r) for _, _, r in data[:4]] == [set("AB"), {"B"}, {"B"}, set("AB")]


def test_non_increasing_time():
    with pytest.raises(ValueError):
        estimate([(1, A), (1, B)])
