import sys
import types

import pytest

from neurodeface import modules


@pytest.fixture
def fake_module_api(monkeypatch):
    calls = []
    api = types.ModuleType("module")

    async def load(spec):
        calls.append(spec)

    api.load = load
    monkeypatch.setitem(sys.modules, "module", api)
    return calls


def test_load_sync_calls_lmod(fake_module_api):
    modules.load_sync("fsl/6.0.4", "dcm2niix")
    assert fake_module_api == ["fsl/6.0.4", "dcm2niix"]


def test_load_sync_inside_running_loop(fake_module_api):
    import asyncio

    async def notebook_cell():
        modules.load_sync("pydeface")   # loop already running, as in Jupyter

    asyncio.run(notebook_cell())
    assert fake_module_api == ["pydeface"]


def test_async_load(fake_module_api):
    import asyncio
    asyncio.run(modules.load("fsl/6.0.4"))
    assert fake_module_api == ["fsl/6.0.4"]


def test_missing_executable():
    with pytest.raises(modules.ModuleLoadError, match="fsl/6.0.4"):
        modules.require_executables(["definitely-not-a-tool-xyz"], "fsl/6.0.4")
