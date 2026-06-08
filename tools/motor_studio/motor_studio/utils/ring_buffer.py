from __future__ import annotations

from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass, field


@dataclass
class RingBuffer:
    maxlen: int
    _values: deque[tuple[float, float]] = field(init=False)

    def __post_init__(self) -> None:
        self._values = deque(maxlen=self.maxlen)

    def append(self, timestamp: float, value: float) -> None:
        self._values.append((timestamp, value))

    def clear(self) -> None:
        self._values.clear()

    def items(self) -> list[tuple[float, float]]:
        return list(self._values)

    def values_since(self, start_time: float) -> tuple[list[float], list[float]]:
        filtered: Iterable[tuple[float, float]] = (
            (timestamp, value) for timestamp, value in self._values if timestamp >= start_time
        )
        xs: list[float] = []
        ys: list[float] = []
        for timestamp, value in filtered:
            xs.append(timestamp)
            ys.append(value)
        return xs, ys
