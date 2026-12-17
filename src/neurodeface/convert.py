"""DICOM to NIfTI conversion with dcm2niix."""
from __future__ import annotations

import logging
import subprocess
from pathlib import Path

log = logging.getLogger(__name__)

DCM2NIIX = "dcm2niix"
DEFAULT_MODULE = "dcm2niix"


def dicom_to_nifti(dicom_dir: Path, out_dir: Path, name: str = "%p_%s") -> Path:
    """Convert one DICOM series to a gzipped NIfTI plus JSON sidecar.

    ``name`` is the dcm2niix ``-f`` pattern (default: protocol_series).
    Raises RuntimeError unless exactly one NIfTI file is written (several
    files mean a multi-echo or otherwise split series that needs a choice).
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = [DCM2NIIX, "-z", "y", "-b", "y", "-f", name, "-o", str(out_dir), str(dicom_dir)]
    log.info("RUN %s", " ".join(cmd))
    subprocess.run(cmd, check=True)
    outputs = sorted(out_dir.glob("*.nii.gz"))
    if len(outputs) != 1:
        found = ", ".join(p.name for p in outputs) or "none"
        raise RuntimeError(f"dcm2niix wrote {len(outputs)} NIfTI files for {dicom_dir} ({found}); expected 1")
    return outputs[0]
