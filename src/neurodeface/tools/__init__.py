from .base import TOOLS, DefaceTool, get_tool, register
from . import fsl_deface, mri_reface, pydeface  # noqa: F401  (registers the tools)

__all__ = ["TOOLS", "DefaceTool", "get_tool", "register"]
