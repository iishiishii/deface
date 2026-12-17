"""Command line: ``neurodeface INPUT OUTPUT --tool fsl [-- extra tool args]``."""
from __future__ import annotations

import argparse
import logging
import sys
from typing import List, Optional

from . import available_tools, deface
from .modules import ModuleLoadError


def build_parser() -> argparse.ArgumentParser:
    tools = available_tools()
    p = argparse.ArgumentParser(
        prog="neurodeface",
        description="Deface MRI DICOM series or NIfTI images with a chosen tool. "
                    "Arguments after a lone '--' go to the tool unchanged.",
    )
    p.add_argument("input", nargs="?", help="DICOM folder, tree with DICOM folders, BIDS folder or NIfTI file")
    p.add_argument("output", nargs="?", help="output folder (outside the input tree)")
    p.add_argument("-t", "--tool", default="mri_reface", choices=sorted(tools),
                   help="defacing tool (default: mri_reface)")
    p.add_argument("-c", "--contrast", action="append", metavar="NAME",
                   help="keep only DICOM series with this Acquisition Contrast, e.g. T2_STAR "
                        "(repeatable; default: all series)")
    p.add_argument("-m", "--module", help="Lmod module for the tool, e.g. fsl/6.0.4 "
                   "(default: " + ", ".join(f"{k}={v}" for k, v in tools.items()) + ")")
    p.add_argument("--dcm2niix-module", help="Lmod module for dcm2niix (default: dcm2niix)")
    p.add_argument("--no-module-load", action="store_true",
                   help="do not load modules; use tools already on PATH")
    p.add_argument("--imtype", help="mri_reface -imType (default: from contrast, else T1)")
    p.add_argument("--nifti-pattern", help="glob of NIfTI files to include, e.g. '*_T1w.nii*'")
    p.add_argument("--overwrite", action="store_true", help="replace existing outputs")
    p.add_argument("--stop-on-error", action="store_true", help="stop at the first failure")
    p.add_argument("--list-tools", action="store_true", help="list tools and default modules, then exit")
    p.add_argument("-v", "--verbose", action="store_true", help="log module loads and commands")
    return p


def main(argv: Optional[List[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    tool_args: List[str] = []
    if "--" in argv:
        split = argv.index("--")
        argv, tool_args = argv[:split], argv[split + 1:]

    parser = build_parser()
    args = parser.parse_args(argv)
    if args.list_tools:
        for name, module in available_tools().items():
            print(f"{name:12s} module: {module}")
        return 0
    if not args.input or not args.output:
        parser.error("INPUT and OUTPUT are required")

    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING,
                        format="%(levelname)s %(message)s")
    opts = {"imtype": args.imtype} if args.imtype else {}
    try:
        results = deface(
            args.input, args.output, args.tool,
            contrasts=args.contrast,
            module=args.module,
            dcm2niix_module=args.dcm2niix_module,
            load_modules=not args.no_module_load,
            nifti_pattern=args.nifti_pattern,
            overwrite=args.overwrite,
            stop_on_error=args.stop_on_error,
            tool_args=tool_args,
            **opts,
        )
    except (ModuleLoadError, FileNotFoundError, ValueError) as exc:
        print(f"neurodeface: {exc}", file=sys.stderr)
        return 2
    return 1 if any(r.status == "failed" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
