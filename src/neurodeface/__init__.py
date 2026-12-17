"""Deface MRI data with mri_reface, pydeface or FSL fsl_deface.

Tools are loaded as Neurodesk / Lmod modules before they run::

    import neurodeface
    await neurodeface.adeface("raw/", "defaced/", tool="fsl", module="fsl/6.0.4")
"""
from .modules import ModuleLoadError, load, load_sync
from .pipeline import Result, adeface, deface
from .tools import TOOLS, DefaceTool, register

__version__ = "0.1.0"


def available_tools() -> dict:
    """Map each tool name to its default Lmod module."""
    return {name: cls.default_module for name, cls in sorted(TOOLS.items())}


__all__ = [
    "DefaceTool", "ModuleLoadError", "Result", "TOOLS", "adeface", "available_tools",
    "deface", "load", "load_sync", "register",
]
