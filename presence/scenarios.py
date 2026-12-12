from dataclasses import replace
from .simulation import Scenario, Segment

SEEDS = (7, 13, 29, 43, 61)
NODES = {"A": (0, 0), "B": (8, 0)}
A = Segment(60, "A", (1, 0))
B = Segment(60, "B", (7, 0))

CASES = {
    "S1": Scenario(NODES, (replace(A, seconds=600),), interval=5),
    "S2": Scenario(NODES, (A, B)),
    "S3": Scenario(NODES, (A, Segment(4, "B", (4.5, 0)), A), interval=2),
    "S4": Scenario(NODES, (Segment(600, "A", (3.95, 0)),), interval=3, noise=3),
    "S5": Scenario(NODES, (A, Segment(150, "away", (1, 0)), B),
                   outages=tuple((k, 60, 210) for k in NODES)),
    "S6": Scenario(NODES, (replace(A, seconds=180),), interval=4,
                   spikes={(40, "B"): 30, (100, "A"): -30}),
}


def calibrated(name, offset):
    return replace(CASES[name], offsets={"A": offset, "B": -offset})
