"""Margin of safety, the way most structures teams write it."""


def margin_of_safety(allowable: float, applied: float, fos: float = 1.0) -> float:
    """MS = allowable / (applied x FoS) - 1.  MS >= 0 passes.

    allowable: material or part strength (e.g. yield stress) in the same unit as `applied`
    applied:   the load effect at limit load (e.g. peak von Mises stress)
    fos:       factor of safety applied to the load effect
    """
    if applied <= 0:
        return float("inf")
    return allowable / (applied * fos) - 1.0
