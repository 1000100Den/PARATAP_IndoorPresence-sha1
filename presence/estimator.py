"""One calibrated receiver per room. Times in seconds, RSSI in dBm."""
from collections import deque
from dataclasses import dataclass
from statistics import median
from typing import Iterable, Mapping


@dataclass(frozen=True)
class Model:
    reference: float = -59
    exponent: float = 2

    def distance(self, rssi):
        return 10 ** ((self.reference - rssi) / (10 * self.exponent))


@dataclass(frozen=True)
class Config:
    window: int = 5
    alpha: float = 0.3
    speed: float = 3
    margin: float = 5
    confirmations: int = 3
    duration: float = 10
    dwell: float = 15
    stale: float = 30
    away: float = 120
    model: Model = Model()


@dataclass(frozen=True)
class State:
    time: float
    room: str | None
    status: str
    margin_db: float | None
    event: str | None = None


class _Receiver:
    def __init__(self, config):
        self.samples = deque(maxlen=config.window)
        self.score = None
        self.last = None
        self.distance = None

    def update(self, t, rssi, config):
        distance = config.model.distance(rssi)
        # A rejected spike must not become the next speed reference.
        if self.last is not None and abs(distance - self.distance) > config.speed * (t - self.last):
            return
        self.last, self.distance = t, distance
        self.samples.append(rssi)
        value = median(self.samples)
        if self.score is None:
            self.score = value
        else:
            self.score += config.alpha * (value - self.score)


def estimate(frames: Iterable[tuple[float, Mapping[str, float]]],
             config: Config = Config()) -> list[State]:
    """Evaluate one tick per frame, including empty ticks during silence."""
    receivers = {}
    if not (config.window >= 1 and 0 < config.alpha <= 1 and config.speed > 0
            and config.model.exponent > 0 and 0 < config.stale < config.away
            and config.confirmations >= 1 and min(config.margin, config.duration, config.dwell) >= 0):
        raise ValueError("invalid filter or timing parameter")
    states = []
    room = candidate = last_rx = previous = None
    switched = float("-inf")
    absent = False
    for t, readings in frames:
        if previous is not None and t <= previous:
            raise ValueError("timestamps must increase")
        previous = t
        event = None
        if readings:
            last_rx = t
        if last_rx is None:
            states.append(State(t, None, "unknown", None))
            continue
        if t - last_rx >= config.away:
            if not absent:
                event = "away"
            absent = True
            room = candidate = None
            receivers.clear()
            switched = float("-inf")
            states.append(State(t, None, "away", None, event))
            continue
        if t - last_rx >= config.stale:
            candidate = None
            if states[-1].status != "stale":
                event = "stale"
            states.append(State(t, room, "stale", None, event))
            continue

        receivers = {k: v for k, v in receivers.items() if t - v.last < config.stale}
        if candidate not in receivers:
            candidate = None
        for key, value in readings.items():
            if key not in receivers:
                receivers[key] = _Receiver(config)
            receivers[key].update(t, value, config)
        scores = {k: v.score for k, v in receivers.items()}
        ranking = sorted(scores, key=lambda k: (-scores[k], k))
        best = ranking[0]
        gap = scores[best] - scores[ranking[1]] if len(ranking) > 1 else None
        if room is None:
            room = best
            event = "return" if absent else "initial"
            absent = False
        elif best == room or scores[best] - scores.get(room, float("-inf")) < config.margin:
            candidate = None
        elif best in readings and receivers[best].last == t:
            if candidate != best:
                candidate, since, count = best, t, 0
            count += 1
            if (count >= config.confirmations and t - since >= config.duration
                    and t - switched >= config.dwell):
                room, switched, candidate = best, t, None
                event = "switch"
        states.append(State(t, room, "present", gap, event))
    return states
