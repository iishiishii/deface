import pytest
from pydicom.uid import generate_uid

from conftest import make_series, write_dicom
from neurodeface.discovery import (
    SeriesError, find_inputs, inspect_series, matches, normalise_contrasts, stage,
)


def test_inspect_single_series_skips_non_dicom(tmp_path):
    d = make_series(tmp_path / "DICOM", n=4)
    info = inspect_series(d)
    assert len(info.images) == 4
    assert info.contrasts == {"T2_STAR"}
    assert info.contrast == "T2_STAR"


def test_mixed_series_is_an_error(tmp_path):
    d = tmp_path / "DICOM"
    write_dicom(d / "a", generate_uid())
    write_dicom(d / "b", generate_uid())
    with pytest.raises(SeriesError, match="multiple"):
        inspect_series(d)


def test_missing_series_uid_is_an_error(tmp_path):
    write_dicom(tmp_path / "DICOM" / "a", "", with_uid=False)
    with pytest.raises(SeriesError, match="SeriesInstanceUID"):
        inspect_series(tmp_path / "DICOM")


def test_contrast_filter(tmp_path):
    info = inspect_series(make_series(tmp_path / "DICOM", contrast="T1"))
    assert matches(info, None)
    assert not matches(info, normalise_contrasts(["t2_star"]))
    assert matches(info, normalise_contrasts("T1"))


def test_find_inputs_tree(tmp_path):
    make_series(tmp_path / "SCANS" / "1" / "DICOM")
    make_series(tmp_path / "SCANS" / "2" / "DICOM")
    (tmp_path / "sub-01" / "anat").mkdir(parents=True)
    (tmp_path / "sub-01" / "anat" / "sub-01_T1w.nii.gz").write_text("x")
    items = find_inputs(tmp_path)
    assert [(i.kind, str(i.relative)) for i in items] == [
        ("dicom", "SCANS/1/DICOM"),
        ("dicom", "SCANS/2/DICOM"),
        ("nifti", "sub-01/anat/sub-01_T1w.nii.gz"),
    ]
    assert [i.kind for i in find_inputs(tmp_path, nifti_pattern=None)] == ["dicom", "dicom"]


def test_find_inputs_single_dicom_dir(tmp_path):
    d = make_series(tmp_path / "DICOM")
    assert [(i.kind, str(i.relative)) for i in find_inputs(d)] == [("dicom", "series")]


def test_stage_renames(tmp_path):
    info = inspect_series(make_series(tmp_path / "DICOM", n=2))
    out = stage(info, tmp_path / "staged")
    assert sorted(p.name for p in out.iterdir()) == ["000000.dcm", "000001.dcm"]
