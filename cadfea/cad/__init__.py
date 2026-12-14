from .base import CadBackend, CadResult, NoCad

__all__ = ["CadBackend", "CadResult", "NoCad", "InventorCad"]


def __getattr__(name):           # import the COM backend only when asked for (pywin32 is Windows-only)
    if name == "InventorCad":
        from .inventor import InventorCad
        return InventorCad
    raise AttributeError(name)
