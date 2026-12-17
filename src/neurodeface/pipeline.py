"""Deface every selected series / image under an input folder."""
from __future__ import annotations

import asyncio
import logging
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Optional, Sequence, Set, Tuple, Union

from . import convert, modules
from .discovery import (
    InputItem,
    SeriesError,
    find_inputs,
    inspect_series,
    matches,
    nifti_stem,
    normalise_contrasts,
    stage,
)
from .tools import DefaceTool, get_tool

log = logging.getLogger(__name__)

PathLike = Union[str, Path]

# BIDS suffix -> DICOM-style contrast name (used for mri_reface -imType)
BIDS_SUFFIX_CONTRAST = {"T1w": "T1", "T2w": "T2", "FLAIR": "FLAIR", "T2starw": "T2_STAR"}

_FAILURES = (SeriesError, RuntimeError, OSError, subprocess.CalledProcessError)


@dataclass
class Result:
    source: Path
    status: str                    # "done", "skipped" or "failed"
    output: Optional[Path] = None
    message: str = ""


@dataclass
class _Job:
    input_root: Path
    output_root: Path
    tool: DefaceTool
    items: List[InputItem]
    contrasts: Optional[Set[str]]
    module_specs: Tuple[str, ...]
    executables: Tuple[str, ...]
    overwrite: bool
    stop_on_error: bool


def _say(msg: str, err: bool = False) -> None:
    print(msg, file=sys.stderr if err else sys.stdout, flush=True)


def _prepare(
    input_root: PathLike,
    output_root: PathLike,
    tool: Union[str, DefaceTool],
    contrasts: Optional[Iterable[str]],
    module: Optional[str],
    dcm2niix_module: Optional[str],
    nifti_pattern: Optional[str],
    dicom_dirname: str,
    overwrite: bool,
    stop_on_error: bool,
    tool_args: Sequence[str],
    tool_opts: dict,
) -> _Job:
    inp = Path(input_root).expanduser().resolve()
    out = Path(output_root).expanduser().resolve()
    if not inp.exists():
        raise FileNotFoundError(f"Input does not exist: {inp}")
    if out == inp or inp in out.parents:
        raise ValueError("Output directory must be outside the input tree.")

    tool_obj = tool if isinstance(tool, DefaceTool) else get_tool(tool)(tool_args, **tool_opts)
    wanted = normalise_contrasts(contrasts)
    if nifti_pattern is None:
        # The contrast filter reads DICOM headers; NIfTI files have none, so a
        # filtered run ignores NIfTI unless a pattern is given explicitly.
        nifti_pattern = "*.nii*" if wanted is None else ""
    items = find_inputs(inp, dicom_dirname=dicom_dirname, nifti_pattern=nifti_pattern or None)

    specs = [module if module is not None else tool_obj.default_module]
    exes = [tool_obj.executable]
    if not tool_obj.accepts_dicom and any(i.kind == "dicom" for i in items):
        specs.append(dcm2niix_module if dcm2niix_module is not None else convert.DEFAULT_MODULE)
        exes.append(convert.DCM2NIIX)
    return _Job(inp, out, tool_obj, items, wanted, tuple(s for s in specs if s),
                tuple(exes), overwrite, stop_on_error)


def _claim(dest: Path, overwrite: bool) -> None:
    """Refuse an existing output, or remove it when overwriting."""
    if not dest.exists():
        return
    if not overwrite:
        raise RuntimeError(f"Output already exists, refusing to overwrite: {dest}")
    if dest.is_dir():
        shutil.rmtree(dest)
    else:
        dest.unlink()


def _copy_sidecar(src_nifti: Path, dest_nifti: Path) -> None:
    sidecar = src_nifti.with_name(nifti_stem(src_nifti) + ".json")
    if sidecar.is_file():
        shutil.copy2(sidecar, dest_nifti.with_name(nifti_stem(dest_nifti) + ".json"))


def _do_dicom(job: _Job, item: InputItem, work: Path) -> Result:
    try:
        info = inspect_series(item.path)
    except SeriesError as exc:
        return Result(item.path, "failed", message=str(exc))
    if not info.images:
        return Result(item.path, "skipped", message="no DICOM images")
    if not matches(info, job.contrasts):
        return Result(item.path, "skipped",
                      message=f"Acquisition Contrast is {sorted(info.contrasts)}")
    _say(f"SELECT {item.path}: {len(info.images)} DICOM images, contrast {info.contrast or 'unknown'}")

    dest_dir = job.output_root / item.relative
    _claim(dest_dir, job.overwrite)
    staged = stage(info, work / "dicom")
    tool = job.tool
    if tool.accepts_dicom:
        dest_dir.parent.mkdir(parents=True, exist_ok=True)
        return Result(item.path, "done", tool.run(staged, dest_dir, info.contrast))

    nifti = convert.dicom_to_nifti(staged, work / "nifti")
    dest_dir.mkdir(parents=True)
    dest = dest_dir / f"{nifti_stem(nifti)}_defaced.nii.gz"
    tool.run(nifti, dest, info.contrast)
    _copy_sidecar(nifti, dest)
    return Result(item.path, "done", dest)


def _do_nifti(job: _Job, item: InputItem) -> Result:
    stem = nifti_stem(item.path)
    parent = job.output_root / item.relative.parent
    tool = job.tool
    dest = parent / (f"{stem}_reface" if tool.output_is_dir else f"{stem}_defaced.nii.gz")
    _claim(dest, job.overwrite)
    contrast = BIDS_SUFFIX_CONTRAST.get(stem.rsplit("_", 1)[-1])
    _say(f"SELECT {item.path}: NIfTI, contrast {contrast or 'unknown'}")
    parent.mkdir(parents=True, exist_ok=True)
    tool.run(item.path, dest, contrast)
    if not tool.output_is_dir:
        _copy_sidecar(item.path, dest)
    return Result(item.path, "done", dest)


def _process(job: _Job) -> List[Result]:
    job.output_root.mkdir(parents=True, exist_ok=True)
    results: List[Result] = []
    with tempfile.TemporaryDirectory(prefix="neurodeface-") as tmp:
        for number, item in enumerate(job.items):
            work = Path(tmp) / f"{number:05d}"
            try:
                if item.kind == "dicom":
                    result = _do_dicom(job, item, work)
                else:
                    result = _do_nifti(job, item)
            except _FAILURES as exc:
                result = Result(item.path, "failed", message=str(exc))
            finally:
                shutil.rmtree(work, ignore_errors=True)
            results.append(result)
            if result.status == "skipped":
                _say(f"SKIP {item.path}: {result.message}")
            elif result.status == "failed":
                _say(f"ERROR {item.path}: {result.message}", err=True)
                if job.stop_on_error:
                    break
            else:
                _say(f"DONE {item.path} -> {result.output}")

    counts = {s: sum(r.status == s for r in results) for s in ("done", "skipped", "failed")}
    _say(f"Finished with {job.tool.name}: {counts['done']} defaced, {counts['skipped']} skipped, "
         f"{counts['failed']} failed. Output: {job.output_root}")
    if counts["done"]:
        _say("Remember to de-identify DICOM/JSON metadata before release.")
    return results


_DOC_ARGS = """
    input_root   DICOM series folder, a tree containing ``DICOM`` folders
                 (e.g. SCANS/*/DICOM), a BIDS folder, or a single NIfTI file.
    output_root  Destination folder; must be outside ``input_root``.
    tool         "mri_reface", "pydeface", "fsl", or a DefaceTool instance.
    contrasts    DICOM Acquisition Contrast values to keep, e.g. {"T2_STAR"}.
                 None (default) keeps every series.
    module       Lmod module for the tool, e.g. "fsl/6.0.4". None uses the
                 tool's default; "" loads nothing.
    dcm2niix_module  Lmod module for dcm2niix (pydeface/fsl on DICOM input).
    load_modules False to skip Lmod and use tools already on PATH.
    nifti_pattern    Glob for NIfTI files to include, e.g. "*_T1w.nii*".
                 Default: all NIfTI when ``contrasts`` is None, none otherwise.
    overwrite    Replace existing outputs instead of failing.
    stop_on_error    Stop at the first failed series.
    tool_args    Extra command-line arguments passed to the tool.
    **tool_opts  Tool options, e.g. ``imtype="T2ST"`` for mri_reface.
"""


def deface(
    input_root: PathLike,
    output_root: PathLike,
    tool: Union[str, DefaceTool] = "mri_reface",
    *,
    contrasts: Optional[Iterable[str]] = None,
    module: Optional[str] = None,
    dcm2niix_module: Optional[str] = None,
    load_modules: bool = True,
    nifti_pattern: Optional[str] = None,
    dicom_dirname: str = "DICOM",
    overwrite: bool = False,
    stop_on_error: bool = False,
    tool_args: Sequence[str] = (),
    **tool_opts,
) -> List[Result]:
    job = _prepare(input_root, output_root, tool, contrasts, module, dcm2niix_module,
                   nifti_pattern, dicom_dirname, overwrite, stop_on_error, tool_args, tool_opts)
    if load_modules:
        modules.load_sync(*job.module_specs)
    modules.require_executables(job.executables, ", ".join(job.module_specs) or None)
    return _process(job)


async def adeface(
    input_root: PathLike,
    output_root: PathLike,
    tool: Union[str, DefaceTool] = "mri_reface",
    *,
    contrasts: Optional[Iterable[str]] = None,
    module: Optional[str] = None,
    dcm2niix_module: Optional[str] = None,
    load_modules: bool = True,
    nifti_pattern: Optional[str] = None,
    dicom_dirname: str = "DICOM",
    overwrite: bool = False,
    stop_on_error: bool = False,
    tool_args: Sequence[str] = (),
    **tool_opts,
) -> List[Result]:
    job = _prepare(input_root, output_root, tool, contrasts, module, dcm2niix_module,
                   nifti_pattern, dicom_dirname, overwrite, stop_on_error, tool_args, tool_opts)
    if load_modules:
        await modules.load(*job.module_specs)
    modules.require_executables(job.executables, ", ".join(job.module_specs) or None)
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, _process, job)


deface.__doc__ = "Deface MRI data with the chosen tool (blocking).\n" + _DOC_ARGS
adeface.__doc__ = ("Deface MRI data with the chosen tool; ``await`` it in a notebook.\n"
                   "Loads modules with ``await module.load(...)``.\n" + _DOC_ARGS)
