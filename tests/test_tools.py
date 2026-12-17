from pathlib import Path

import pytest

import neurodeface
from neurodeface.tools import get_tool


def test_registry():
    assert set(neurodeface.available_tools()) >= {"mri_reface", "pydeface", "fsl"}
    with pytest.raises(ValueError):
        get_tool("nope")


def test_commands():
    src, dest = Path("in.nii.gz"), Path("out.nii.gz")
    assert get_tool("fsl")(["-f", "0.5"]).command(src, dest) == ["fsl_deface", src, dest, "-f", "0.5"]
    assert get_tool("pydeface")().command(src, dest) == ["pydeface", src, "--outfile", dest, "--force"]


def test_mri_reface_imtype(monkeypatch):
    monkeypatch.delenv("REFACE_CMD", raising=False)
    tool = get_tool("mri_reface")()
    assert tool.command(Path("s"), Path("o"), "T2_STAR")[-2:] == ["-imType", "T2ST"]
    assert tool.imtype(None) == "T1"
    assert get_tool("mri_reface")(imtype="FLAIR").imtype("T2_STAR") == "FLAIR"
    monkeypatch.setenv("REFACE_CMD", "/opt/reface.sh")
    assert tool.command(Path("s"), Path("o"))[0] == "/opt/reface.sh"
