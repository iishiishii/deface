import os
import stat
from pathlib import Path

import pytest
import pydicom
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.uid import ExplicitVRLittleEndian, MRImageStorage, generate_uid


def write_dicom(path: Path, series_uid: str, contrast: str = "T2_STAR", with_uid: bool = True):
    meta = FileMetaDataset()
    meta.MediaStorageSOPClassUID = MRImageStorage
    meta.MediaStorageSOPInstanceUID = generate_uid()
    meta.TransferSyntaxUID = ExplicitVRLittleEndian
    ds = Dataset()
    ds.file_meta = meta
    ds.SOPClassUID = MRImageStorage
    ds.SOPInstanceUID = meta.MediaStorageSOPInstanceUID
    if with_uid:
        ds.SeriesInstanceUID = series_uid
    if contrast:
        ds.AcquisitionContrast = contrast
    ds.preamble = b"\0" * 128
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        ds.save_as(path, enforce_file_format=True)   # pydicom >= 3
    except TypeError:
        ds.is_little_endian, ds.is_implicit_VR = True, False
        ds.save_as(path, write_like_original=False)  # pydicom 2.x


def make_series(folder: Path, n: int = 3, contrast: str = "T2_STAR") -> Path:
    uid = generate_uid()
    for i in range(n):
        write_dicom(folder / f"IM{i:04d}", uid, contrast)
    (folder / "catalog.xml").write_text("<xml/>")
    return folder


FAKE_TOOLS = {
    # copies input to output; records its arguments
    "fsl_deface": 'echo "$@" >> "$FAKE_LOG"; cp "$1" "$2"',
    "pydeface": 'echo "$@" >> "$FAKE_LOG"; cp "$1" "$3"',
    "run_mri_reface.sh": 'echo "$@" >> "$FAKE_LOG"; mkdir -p "$2/dcm"; cp "$1"/* "$2/dcm/" 2>/dev/null || cp "$1" "$2/"',
    # dcm2niix -z y -b y -f NAME -o OUT IN
    "dcm2niix": 'echo "$@" >> "$FAKE_LOG"; echo nii > "$8/scan_1.nii.gz"; echo "{}" > "$8/scan_1.json"',
}


@pytest.fixture
def fake_tools(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name, body in FAKE_TOOLS.items():
        exe = bin_dir / name
        exe.write_text("#!/bin/sh\nset -e\n" + body + "\n")
        exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    log = tmp_path / "calls.log"
    log.touch()
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_LOG", str(log))
    monkeypatch.delenv("REFACE_CMD", raising=False)
    return log
