"""Design variables and design points."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Dict, Iterable, List


@dataclass(frozen=True)
class Variable:
    """One continuous design variable with bounds (SI or mm, your choice, but be consistent)."""

    name: str
    lower: float
    upper: float
    start: float
    unit: str = ""

    def __post_init__(self):
        if not self.lower <= self.start <= self.upper:
            raise ValueError(f"{self.name}: start {self.start} outside [{self.lower}, {self.upper}]")

    def to_unit(self, value: float) -> float:
        """Map a value to [0, 1] (optimisers work better on normalised variables)."""
        return (value - self.lower) / (self.upper - self.lower)

    def from_unit(self, u: float) -> float:
        return self.lower + u * (self.upper - self.lower)


class Design(dict):
    """A design point: {variable name: value}. Hashable key for caching FEA runs."""

    def key(self, ndigits: int = 6) -> str:
        rounded = {k: round(float(v), ndigits) for k, v in sorted(self.items())}
        return hashlib.sha1(json.dumps(rounded).encode()).hexdigest()[:10]

    @staticmethod
    def from_vector(variables: Iterable[Variable], x: Iterable[float]) -> "Design":
        return Design({v.name: float(xi) for v, xi in zip(variables, x)})

    def vector(self, variables: List[Variable]) -> List[float]:
        return [self[v.name] for v in variables]

    def label(self) -> str:
        return "  ".join(f"{k} {v:.3f}" for k, v in self.items())


def merged(design: Dict[str, float], fixed: Dict[str, float]) -> Dict[str, float]:
    """Design variables plus fixed parameters, as sent to the CAD and FEA backends."""
    out = dict(fixed)
    out.update(design)
    return out
