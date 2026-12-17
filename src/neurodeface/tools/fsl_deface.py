from __future__ import annotations

from pathlib import Path
from typing import Optional

from .base import DefaceTool, register


@register
class FslDeface(DefaceTool):
    """FSL fsl_deface: removes the face of a NIfTI image."""

    name = "fsl"
    default_module = "fsl/6.0.4"
    executable = "fsl_deface"

    def command(self, src: Path, dest: Path, contrast: Optional[str] = None) -> list:
        return [self.executable, src, dest, *self.extra_args]
