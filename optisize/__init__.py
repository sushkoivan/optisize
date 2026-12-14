"""optisize: a closed design loop of parametric CAD, a cheap hand-calc screen and FEA.

The idea in one line: optimise on the hand calc (milliseconds), verify the optimum with CAD + FEA
(minutes), correct the hand calc with what the FEA saw, repeat until the FEA-verified design has a
margin of safety just above zero.
"""
from .design import Variable, Design
from .margins import margin_of_safety
from .loop import Problem, CalibratedLoop, LoopResult

__all__ = ["Variable", "Design", "margin_of_safety", "Problem", "CalibratedLoop", "LoopResult"]
__version__ = "0.1.0"
