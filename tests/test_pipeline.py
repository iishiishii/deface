import asyncio

import pytest

from conftest import make_series
from neurodeface import adeface, deface
from neurodeface.cli import main


@pytest.fixture
def tree(tmp_path):
    root = tmp_path / "in"
    make_series(root / "SCANS" / "1" / "DICOM", contrast="T2_STAR")
    make_series(root / "SCANS" / "2" / "DICOM", contrast="T1")
    return root


def test_output_inside_input_refused(tree):
    with pytest.raises(ValueError, match="outside"):
        deface(tree, tree / "out", load_modules=False)


def test_mri_reface_contrast_filter(tree, tmp_path, fake_tools):
    out = tmp_path / "out"
    results = deface(tree, out, "mri_reface", contrasts={"T2_STAR"}, load_modules=False)
    assert [r.status for r in results] == ["done", "skipped"]
    assert (out / "SCANS" / "1" / "DICOM" / "dcm").is_dir()
    assert not (out / "SCANS" / "2").exists()
    assert "-imType T2ST" in fake_tools.read_text()


def test_fsl_converts_dicom(tree, tmp_path, fake_tools):
    out = tmp_path / "out"
    results = deface(tree, out, "fsl", load_modules=False)
    assert [r.status for r in results] == ["done", "done"]
    assert (out / "SCANS" / "1" / "DICOM" / "scan_1_defaced.nii.gz").is_file()
    assert (out / "SCANS" / "1" / "DICOM" / "scan_1_defaced.json").is_file()
    assert fake_tools.read_text().count("-z y -b y") == 2


def test_refuses_overwrite_then_overwrites(tree, tmp_path, fake_tools):
    out = tmp_path / "out"
    deface(tree, out, "pydeface", load_modules=False)
    again = deface(tree, out, "pydeface", load_modules=False)
    assert {r.status for r in again} == {"failed"}
    assert "refusing to overwrite" in again[0].message
    assert {r.status for r in deface(tree, out, "pydeface", load_modules=False, overwrite=True)} == {"done"}


def test_nifti_input_and_sidecar(tmp_path, fake_tools):
    anat = tmp_path / "bids" / "sub-01" / "anat"
    anat.mkdir(parents=True)
    (anat / "sub-01_T1w.nii.gz").write_text("img")
    (anat / "sub-01_T1w.json").write_text("{}")
    out = tmp_path / "out"
    asyncio.run(adeface(tmp_path / "bids", out, "fsl", load_modules=False))
    assert (out / "sub-01" / "anat" / "sub-01_T1w_defaced.nii.gz").read_text() == "img"
    assert (out / "sub-01" / "anat" / "sub-01_T1w_defaced.json").is_file()


def test_cli_exit_codes(tree, tmp_path, fake_tools, capsys):
    out = tmp_path / "out"
    assert main([str(tree), str(out), "--tool", "fsl", "--no-module-load", "--", "-f", "0.4"]) == 0
    assert "-f 0.4" in fake_tools.read_text()
    assert main([str(tree), str(out), "--tool", "fsl", "--no-module-load"]) == 1   # outputs exist
    assert main(["--list-tools"]) == 0
    assert "fsl/6.0.4" in capsys.readouterr().out
