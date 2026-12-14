"""FEA backend interface."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Dict, Optional


class FeaError(RuntimeError):
    pass


@dataclass
class FeaResult:
    responses: Dict[str, float]               # e.g. {"peak_mises": 212.4, "max_u": 0.031}
    files: Dict[str, str] = field(default_factory=dict)   # e.g. {"png": ..., "odb": ...}
    info: Dict = field(default_factory=dict)  # mesh size, element count, run time


class FeaBackend:
    name = "base"

    def evaluate(self, params: Dict[str, float], workdir: str, tag: str,
                 step_file: Optional[str] = None, mesh_factor: float = 1.0) -> FeaResult:
        raise NotImplementedError


class FakeFea(FeaBackend):
    """Stand-in FEA from a Python function. For tests and for trying the loop without a solver.

    fn(params, mesh_factor) -> {"response": value, ...}
    """

    name = "fake"

    def __init__(self, fn: Callable[[Dict[str, float], float], Dict[str, float]]):
        self.fn = fn
        self.calls = 0

    def evaluate(self, params, workdir, tag, step_file=None, mesh_factor=1.0):
        self.calls += 1
        return FeaResult(responses=dict(self.fn(params, mesh_factor)), info={"mesh_factor": mesh_factor})
