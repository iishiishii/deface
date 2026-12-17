from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Optional

from .base import DefaceTool, register

log = logging.getLogger(__name__)

# DICOM Acquisition Contrast (0008,9209) -> mri_reface -imType
CONTRAST_TO_IMTYPE = {
    "T1": "T1",
    "T2": "T2",
    "T2_STAR": "T2ST",
    "FLAIR": "FLAIR",
}


@register
class MriReface(DefaceTool):
    """mri_reface (Mayo Clinic): replaces the face; reads DICOM or NIfTI.

    Options: ``imtype`` forces ``-imType``; otherwise it is chosen from the
    series' Acquisition Contrast (T1 when unknown). The ``REFACE_CMD``
    environment variable overrides the executable, as in deface.sh.
    """

    name = "mri_reface"
    default_module = "mri_reface"
    accepts_dicom = True
    output_is_dir = True

    @property
    def executable(self) -> str:  # type: ignore[override]
        return os.environ.get("REFACE_CMD", "run_mri_reface.sh")

    def imtype(self, contrast: Optional[str]) -> str:
        if self.options.get("imtype"):
            return self.options["imtype"]
        if contrast in CONTRAST_TO_IMTYPE:
            return CONTRAST_TO_IMTYPE[contrast]
        if contrast:
            log.warning("No mri_reface -imType known for contrast %s; using T1", contrast)
        return "T1"

    def command(self, src: Path, dest: Path, contrast: Optional[str] = None) -> list:
        return [self.executable, src, dest, "-imType", self.imtype(contrast), *self.extra_args]

    def check_output(self, src: Path, dest: Path) -> None:
        super().check_output(src, dest)
        if src.is_dir() and not (dest / "dcm").is_dir():
            raise RuntimeError(f"Expected refaced DICOM output missing: {dest / 'dcm'}")
