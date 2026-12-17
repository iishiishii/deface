"""Find DICOM series and NIfTI files, read DICOM headers, filter and stage series.

Ported from the Python embedded in deface.sh.
"""
from __future__ import annotations

import fnmatch
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, List, Optional, Set


class SeriesError(RuntimeError):
    """A folder holds malformed or mixed DICOM data."""


@dataclass
class InputItem:
    kind: str          # "dicom" (a series folder) or "nifti" (one file)
    path: Path
    relative: Path     # path relative to the input root, used for the output path


@dataclass
class SeriesInfo:
    source: Path
    images: List[Path] = field(default_factory=list)
    series_uid: str = ""
    contrasts: Set[str] = field(default_factory=set)

    @property
    def contrast(self) -> Optional[str]:
        """The single Acquisition Contrast of the series, or None."""
        known = self.contrasts - {""}
        return next(iter(known)) if len(known) == 1 else None


def is_nifti(path: Path) -> bool:
    return path.name.endswith((".nii", ".nii.gz"))


def nifti_stem(path: Path) -> str:
    name = path.name
    return name[: -len(".nii.gz")] if name.endswith(".nii.gz") else name[: -len(".nii")]


def find_inputs(
    root: Path,
    dicom_dirname: str = "DICOM",
    nifti_pattern: Optional[str] = "*.nii*",
) -> List[InputItem]:
    """List what to deface under ``root``.

    - ``root`` is a NIfTI file: that file.
    - ``root`` is named ``DICOM``: that one series (output name ``series``,
      as in deface.sh).
    - otherwise: every folder named ``DICOM`` below ``root``, plus every NIfTI
      file matching ``nifti_pattern`` (None disables NIfTI search). When
      nothing is found, ``root`` itself is treated as one DICOM series.
    """
    if root.is_file():
        if not is_nifti(root):
            raise ValueError(f"Input file is not NIfTI: {root}")
        return [InputItem("nifti", root, Path(root.name))]
    if root.name == dicom_dirname:
        return [InputItem("dicom", root, Path("series"))]

    items = [
        InputItem("dicom", d, d.relative_to(root))
        for d in sorted(root.rglob(dicom_dirname))
        if d.is_dir()
    ]
    if nifti_pattern:
        dicom_dirs = [i.path for i in items]
        for f in sorted(root.rglob("*")):
            if (
                f.is_file()
                and is_nifti(f)
                and fnmatch.fnmatch(f.name, nifti_pattern)
                and not any(d in f.parents for d in dicom_dirs)
            ):
                items.append(InputItem("nifti", f, f.relative_to(root)))
    if not items:
        items = [InputItem("dicom", root, Path("series"))]
    return items


def inspect_series(source: Path) -> SeriesInfo:
    """Read the DICOM headers of the files directly inside ``source``.

    Non-DICOM files (scan catalogues, XML) are ignored. Raises SeriesError for
    an unreadable header, a missing SeriesInstanceUID, or several series in
    one folder.
    """
    import pydicom
    from pydicom.errors import InvalidDicomError

    info = SeriesInfo(source)
    uids = set()
    for path in sorted(source.iterdir()):
        if not path.is_file():
            continue
        try:
            ds = pydicom.dcmread(path, stop_before_pixels=True)
        except InvalidDicomError:
            continue
        except Exception as exc:
            raise SeriesError(f"Cannot read DICOM header {path}: {exc}") from exc
        if not hasattr(ds, "SeriesInstanceUID"):
            raise SeriesError(f"Missing SeriesInstanceUID: {path}")
        uids.add(str(ds.SeriesInstanceUID))
        info.contrasts.add(str(ds.get("AcquisitionContrast", "")).strip().upper())
        info.images.append(path)
    if len(uids) > 1:
        raise SeriesError(f"{source} contains multiple DICOM series")
    info.series_uid = next(iter(uids), "")
    return info


def normalise_contrasts(contrasts: Optional[Iterable[str]]) -> Optional[Set[str]]:
    if contrasts is None:
        return None
    if isinstance(contrasts, str):
        contrasts = [contrasts]
    result = {c.strip().upper() for c in contrasts if c.strip()}
    return result or None


def matches(info: SeriesInfo, contrasts: Optional[Set[str]]) -> bool:
    """True if every image has one of ``contrasts`` (None accepts all)."""
    if contrasts is None:
        return True
    return bool(info.contrasts) and info.contrasts <= contrasts


def stage(info: SeriesInfo, dest: Path) -> Path:
    """Copy the series' images into ``dest`` as 000000.dcm, 000001.dcm, ..."""
    dest.mkdir(parents=True, exist_ok=True)
    for number, path in enumerate(info.images):
        shutil.copy2(path, dest / f"{number:06d}.dcm")
    return dest
