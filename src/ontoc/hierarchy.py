"""Iterative single-inheritance analysis shared by the frontend and verifier."""

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(slots=True)
class Hierarchy:
    order: tuple[str, ...]
    cycles: tuple[tuple[str, ...], ...]
    intervals: dict[str, tuple[int, int]]

    def within(self, child: str, ancestor: str) -> bool:
        child_start, _ = self.intervals[child]
        start, end = self.intervals[ancestor]
        return start <= child_start < end


def analyze_hierarchy(parents: Mapping[str, str | None]) -> Hierarchy:
    order: list[str] = []
    seen: set[str] = set()
    usable: set[str] = set()
    cycles: list[tuple[str, ...]] = []
    for start in sorted(parents):
        if start in seen:
            continue
        positions: dict[str, int] = {}
        chain: list[str] = []
        current: str | None = start
        while current is not None and current in parents and current not in seen:
            if current in positions:
                cycle = chain[positions[current] :]
                first = cycle.index(min(cycle))
                cycles.append(tuple(cycle[first:] + cycle[:first]))
                break
            positions[current] = len(chain)
            chain.append(current)
            current = parents[current]
        seen.update(chain)
        if current is None or current in usable:
            order.extend(reversed(chain))
            usable.update(chain)

    children: dict[str | None, list[str]] = defaultdict(list)
    for node in order:
        children[parents[node]].append(node)
    starts: dict[str, int] = {}
    intervals: dict[str, tuple[int, int]] = {}
    pending = [(root, False) for root in reversed(children[None])]
    while pending:
        node, exiting = pending.pop()
        if exiting:
            intervals[node] = (starts[node], len(starts))
        else:
            starts[node] = len(starts)
            pending.append((node, True))
            pending.extend((child, False) for child in reversed(children[node]))
    return Hierarchy(tuple(order), tuple(cycles), intervals)
