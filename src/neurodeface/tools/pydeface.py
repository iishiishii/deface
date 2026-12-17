from __future__ import annotations

from pathlib import Path
from typing import Optional

from .base import DefaceTool, register


@register
class PyDeface(DefaceTool):
    """pydeface (Poldrack lab): masks the face of a NIfTI image."""

    name = "pydeface"
    default_module = "pydeface"
    executable = "pydeface"

    def command(self, src: Path, dest: Path, contrast: Optional[str] = None) -> list:
        return [self.executable, src, "--outfile", dest, "--force", *self.extra_args]
