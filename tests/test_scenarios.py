from dataclasses import dataclass
from statistics import mean, quantiles

import pytest

from presence.estimator import estimate
from presence.scenarios import CASES, SEEDS, calibrated
from presence.simulation import trace


@dataclass(frozen=True)
class Metrics:
    switches: int
    delay: int | None
    error: float
    margins: tuple[float, ...]


def run(case, seed):
    data = list(trace(case, seed))
    states = estimate((t, readings) for t, _, readings in data)
    assert len(states) == len(data)
    switches = [s.time for s in states if s.event == "switch"]
    entry = case.path[0].seconds
    delay = switches[0] - entry if switches and len(case.path) == 2 else None
    wrong = sum((state.room or state.status) != label
                for state, (_, label, _) in zip(states, data))
    margins = tuple(s.margin_db for s in states if s.margin_db is not None)
    return Metrics(len(switches), delay, wrong / len(data), margins), states


def series(case):
    results = []
    for seed in SEEDS:
        result = run(case, seed)
        assert result == run(case, seed)
        results.append(result)
    return results


def report(capsys, name, metrics):
    def summary(values):
        return f"{mean(values):.2f}/{max(values):.2f}" if values else "-"

    switches = summary([m.switches for m in metrics])
    delays = summary([m.delay for m in metrics if m.delay is not None])
    errors = summary([100 * m.error for m in metrics])
    with capsys.disabled():
        print(f"\n{name} mean/max | switches {switches} | delay(s) {delays} | error(%) {errors}")
        if name == "S4":
            cuts = quantiles([v for m in metrics for v in m.margins], n=20, method="inclusive")
            print(f"margin(dB) p05/p50/p95 = {cuts[0]:.3f}/{cuts[9]:.3f}/{cuts[18]:.3f}")


def meets(name, m):
    if name == "S1":
        return m.switches == 0 and m.error == 0
    assert name == "S2"
    return m.switches == 1 and 5 <= m.delay <= 20


@pytest.mark.parametrize("name", CASES)
def test_scenario(name, capsys):
    results = series(CASES[name])
    report(capsys, name, [m for m, _ in results])
    for m, states in results:
        assert states[0].room == "A" or name == "S4"
        if name in ("S1", "S2"):
            assert meets(name, m)
        elif name in ("S3", "S6"):
            assert m.switches == 0
        elif name == "S4":
            assert m.switches <= 2
        elif name == "S5":
            assert [(s.time, s.event) for s in states if s.event] == [
                (0, "initial"), (89, "stale"), (179, "away"), (210, "return")]
            for s in states:
                if s.time < 89:
                    assert (s.room, s.status) == ("A", "present")
                elif s.time < 179:
                    assert (s.room, s.status) == ("A", "stale")
                elif s.time < 210:
                    assert (s.room, s.status) == (None, "away")
                else:
                    assert (s.room, s.status) == ("B", "present")


def test_s7(capsys):
    for magnitude in range(1, 11):
        passed = True
        for name in ("S1", "S2"):
            metrics = [m for sign in (-1, 1)
                       for m, _ in series(calibrated(name, sign * magnitude))]
            report(capsys, f"S7/{name} ±{magnitude}dB", metrics)
            passed &= all(meets(name, m) for m in metrics)
        if not passed:
            break
    limit = magnitude if passed else magnitude - 1
    with capsys.disabled():
        print(f"S7 max passing offset per node = {limit} dB (grid 1..10)")
    assert limit >= 4  # Regression floor on the fixed grid (required range ±2 dB).
