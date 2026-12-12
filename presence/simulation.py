from dataclasses import dataclass, field
from math import dist, log10
from random import Random
from typing import Mapping

from .estimator import Model

Point = tuple[float, float]


@dataclass(frozen=True)
class Segment:
    seconds: int
    label: str
    position: Point


@dataclass(frozen=True)
class Scenario:
    nodes: Mapping[str, Point]
    path: tuple[Segment, ...]
    interval: int = 1
    noise: float = 1.0
    model: Model = Model()
    offsets: Mapping[str, float] = field(default_factory=dict)
    outages: tuple[tuple[str, int, int], ...] = ()
    spikes: Mapping[tuple[int, str], float] = field(default_factory=dict)


def trace(case: Scenario, seed: int):
    rng = Random(seed)
    start = 0
    for segment in case.path:
        end = start + segment.seconds
        for t in range(start + (-start % case.interval), end, case.interval):
            readings = {}
            for node, point in sorted(case.nodes.items()):
                distance = max(0.1, dist(point, segment.position))
                signal = case.model.reference - 10 * case.model.exponent * log10(distance)
                signal += rng.gauss(0, case.noise)
                if any(k == node and a <= t < b for k, a, b in case.outages):
                    continue
                readings[node] = signal + case.offsets.get(node, 0) + case.spikes.get((t, node), 0)
            yield t, segment.label, readings
        start = end
