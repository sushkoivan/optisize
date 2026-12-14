"""CAD backend interface."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Optional


@dataclass
class CadResult:
    step_file: Optional[str]          # STEP the FEA imports; None = the FEA script builds its own geometry
    volume_mm3: Optional[float] = None
    bbox_mm: Optional[list] = None    # [[xmin, ymin, zmin], [xmax, ymax, zmax]]
    extra: Dict = field(default_factory=dict)


class CadBackend:
    """Turns a parameter set into geometry."""

    name = "base"

    def build(self, params: Dict[str, float], workdir: str, tag: str) -> CadResult:
        raise NotImplementedError

    def close(self):
        pass


class NoCad(CadBackend):
    """No CAD in the loop: the FEA script draws the geometry itself from the parameters.

    Useful when no CAD licence is around, and as a check: the same design built natively in the FEA
    pre-processor and imported from CAD must give the same answer.
    """

    name = "none"

    def build(self, params, workdir, tag):
        return CadResult(step_file=None)
