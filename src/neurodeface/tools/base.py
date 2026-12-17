"""Deface tool interface and registry."""
from __future__ import annotations

import logging
import subprocess
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Dict, Optional, Sequence, Type

log = logging.getLogger(__name__)

TOOLS: Dict[str, Type["DefaceTool"]] = {}


def register(cls: Type["DefaceTool"]) -> Type["DefaceTool"]:
    """Class decorator: make a tool available by its ``name``."""
    TOOLS[cls.name] = cls
    return cls


def get_tool(name: str) -> Type["DefaceTool"]:
    try:
        return TOOLS[name]
    except KeyError:
        raise ValueError(f"Unknown tool {name!r}; choose from {sorted(TOOLS)}") from None


class DefaceTool(ABC):
    """One defacing program.

    Subclasses set:
      name            -- key used in ``deface(tool=...)`` and ``--tool``
      default_module  -- Lmod module spec loaded before running
      executable      -- program that must be on PATH after loading
      accepts_dicom   -- True if the tool reads a DICOM folder directly;
                         otherwise DICOM series are converted to NIfTI first
      output_is_dir   -- True if ``run`` writes into a directory, False if it
                         writes a single ``.nii.gz`` file
    """

    name: str = ""
    default_module: str = ""
    executable: str = ""
    accepts_dicom: bool = False
    output_is_dir: bool = False

    def __init__(self, extra_args: Sequence[str] = (), **options):
        self.extra_args = list(extra_args)
        self.options = options

    @abstractmethod
    def command(self, src: Path, dest: Path, contrast: Optional[str] = None) -> list:
        """Return the command line that defaces ``src`` into ``dest``."""

    def run(self, src: Path, dest: Path, contrast: Optional[str] = None) -> Path:
        cmd = [str(c) for c in self.command(src, dest, contrast)]
        log.info("RUN %s", " ".join(cmd))
        subprocess.run(cmd, check=True)
        self.check_output(src, dest)
        return dest

    def check_output(self, src: Path, dest: Path) -> None:
        if not dest.exists():
            raise RuntimeError(f"{self.name} finished but did not write {dest}")
