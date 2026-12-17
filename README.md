# neurodeface

Deface MRI data with the tool of your choice:

| `tool`       | Program              | Default Lmod module | Input                          |
|--------------|----------------------|---------------------|--------------------------------|
| `mri_reface` | `run_mri_reface.sh`  | `mri_reface`        | DICOM series or NIfTI          |
| `pydeface`   | `pydeface`           | `pydeface`          | NIfTI (DICOM converted first)  |
| `fsl`        | `fsl_deface`         | `fsl/6.0.4`         | NIfTI (DICOM converted first)  |

The package loads each tool through the Neurodesk Python Lmod API (`import module`;
`await module.load(...)`). You do not need to run `ml ...` first. For pydeface and fsl, DICOM
series are converted with `dcm2niix` (module `dcm2niix`).

This is a Python port of `../deface.sh`. Differences: you choose the tool, the contrast filter
is optional, and NIfTI/BIDS input is accepted.

## Install

```bash
pip install -e ./deface_pkg            # in the Neurodesk Python environment
```

## In a Neurodesk notebook

```python
import neurodeface

neurodeface.available_tools()
# {'fsl': 'fsl/6.0.4', 'mri_reface': 'mri_reface', 'pydeface': 'pydeface'}

# FSL, a specific module version, every series/image under raw/
results = await neurodeface.adeface("raw/", "defaced/", tool="fsl", module="fsl/6.0.4")

# Same behaviour as deface.sh: mri_reface, T2_STAR series only
results = await neurodeface.adeface("raw/", "defaced_t2s/", tool="mri_reface",
                                    contrasts={"T2_STAR"})

# pydeface on BIDS T1w images only, extra pydeface arguments
results = await neurodeface.adeface("bids/", "defaced_bids/", tool="pydeface",
                                    nifti_pattern="*_T1w.nii*", tool_args=["--cost", "corratio"])

[r for r in results if r.status == "failed"]
```

`neurodeface.deface(...)` takes the same arguments and blocks. It also works in a notebook
without `await`.

Load modules yourself, or skip loading:

```python
await neurodeface.load("fsl/6.0.4", "dcm2niix")       # same as module.load for each one
neurodeface.deface("raw/", "out/", tool="fsl", load_modules=False)
```

## Command line

```bash
neurodeface raw/ defaced/ --tool fsl --module fsl/6.0.4
neurodeface raw/ defaced/ --tool mri_reface --contrast T2_STAR      # = deface.sh
neurodeface bids/ out/ --tool pydeface --nifti-pattern '*_T1w.nii*' -- --cost corratio
neurodeface --list-tools
```

Everything after a lone `--` goes to the tool unchanged. Exit code: 0 = ok, 1 = some series
failed, 2 = bad arguments or a module/tool could not be found.

Other options: `--imtype` (mri_reface `-imType`; default comes from the contrast: T2_STAR→T2ST,
T1, T2, FLAIR, else T1), `--dcm2niix-module`, `--no-module-load`, `--overwrite`,
`--stop-on-error`, `-v` (log module loads and commands).

## What is processed

- One folder named `DICOM` → that series (output `OUTPUT/series`).
- A tree → every `DICOM` folder (e.g. `SCANS/*/DICOM`) plus every NIfTI file. If nothing is
  found, the input folder itself is treated as one DICOM series.
- A single `.nii`/`.nii.gz` file → that file.

Each DICOM folder must hold exactly one series. Non-DICOM files are ignored. `contrasts`
filters DICOM series by Acquisition Contrast (0008,9209). NIfTI files have no such header, so
a run with `contrasts` set skips NIfTI files unless you also pass `nifti_pattern`.

## Output

The output keeps the input's relative paths:

- mri_reface, DICOM input: `OUTPUT/<rel>/` (refaced DICOM in `dcm/`, as with deface.sh)
- pydeface/fsl, DICOM input: `OUTPUT/<rel>/<protocol>_<series>_defaced.nii.gz` + `.json`
- NIfTI input: `OUTPUT/<rel_dir>/<name>_defaced.nii.gz` (+ sidecar JSON if present), or
  `<name>_reface/` for mri_reface

An existing output is never overwritten unless you pass `overwrite=True`. Defacing does not
remove identifying metadata: de-identify DICOM headers and JSON sidecars before you release data.

## Add another tool

```python
from neurodeface import DefaceTool, register

@register
class Quickshear(DefaceTool):
    name = "quickshear"
    default_module = "quickshear"
    executable = "quickshear"
    def command(self, src, dest, contrast=None):
        return [self.executable, src, self.options["mask"], dest, *self.extra_args]

neurodeface.deface("in/", "out/", tool="quickshear", mask="brain_mask.nii.gz")
```

## Tests

```bash
pip install -e './deface_pkg[dev]' && pytest deface_pkg/tests
```

The tests use fake tool executables, so FSL, pydeface and mri_reface are not needed.
