"""Load Neurodesk / Lmod modules from Python.

Neurodesk notebooks expose the Lmod Python API as ``import module`` (the ``lmod``
package on PyPI provides the same API as ``import lmod``)::

    import module
    await module.load('fsl/6.0.4')
    await module.list()

``module.load`` updates ``os.environ`` of the running process, so tools started
afterwards with ``subprocess`` find the loaded binaries on ``PATH``.
"""
from __future__ import annotations

import asyncio
import concurrent.futures
import importlib
import inspect
import logging
import shutil
from typing import Iterable, Optional

log = logging.getLogger(__name__)


class ModuleLoadError(RuntimeError):
    """A module could not be loaded, or its executable is not on PATH afterwards."""


def _lmod_api():
    """Return the Lmod Python API object, or None when it is not installed."""
    for name in ("module", "lmod"):
        try:
            api = importlib.import_module(name)
        except ImportError:
            continue
        if hasattr(api, "load"):
            return api
    return None


async def load(*specs: str) -> None:
    """Load each module spec, e.g. ``load('fsl/6.0.4', 'dcm2niix')``.

    When no Lmod API is importable, log a warning and assume the tools are
    already on PATH (for example on a machine with a local FSL install).
    """
    specs = tuple(s for s in specs if s)
    if not specs:
        return
    api = _lmod_api()
    if api is None:
        log.warning(
            "Lmod Python API not found (import module / import lmod); "
            "not loading %s, expecting the tools on PATH", ", ".join(specs)
        )
        return
    for spec in specs:
        log.info("module load %s", spec)
        try:
            result = api.load(spec)
            if inspect.isawaitable(result):
                await result
        except Exception as exc:  # the API raises varied errors
            raise ModuleLoadError(f"module load {spec} failed: {exc}") from exc


def load_sync(*specs: str) -> None:
    """Blocking version of :func:`load`.

    Works inside Jupyter too: when an event loop is already running in this
    thread, the coroutine runs on a new loop in a worker thread. The
    environment changes still apply, because threads share ``os.environ``.
    """
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        asyncio.run(load(*specs))
        return
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        pool.submit(asyncio.run, load(*specs)).result()


def require_executables(executables: Iterable[str], module_hint: Optional[str] = None) -> None:
    """Raise ModuleLoadError for each executable missing from PATH."""
    missing = [exe for exe in executables if shutil.which(exe) is None]
    if missing:
        hint = f" (from module {module_hint!r})" if module_hint else ""
        raise ModuleLoadError(
            f"Cannot find {', '.join(missing)} on PATH{hint}; "
            "load the module or install the tool first."
        )
