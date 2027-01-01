"""Print an NVreg_RmMsg value for the current RM pressure trace sources."""
import argparse
from pathlib import Path
import re
import shlex
import subprocess

RM = Path(__file__).resolve().parents[1] / "src/nvidia"
REPORT = re.compile(
    r'nvDbg_Printf\("([^"]+)",\s*(\d+),\s*__FUNCTION__,\s*0x3,\s*'
    r'"NVRM"\s*": "\s*"((?:PMA|DMA|VA|RS|Context) [^":]+):'
)


def sites(cc, enabled):
    # Use the same common RM flags as tests/rm/check-series.py. A multiline
    # macro can expand __LINE__ at different positions across compilers.
    make = (RM / "Makefile").read_text()
    make = make.replace("$(SRC_COMMON)", "../common").replace("$(MBEDTLS_VERSION)", "3.6.2")
    make = make.replace("$(CONDITIONAL_CFLAGS)", "")
    flags = shlex.split(" ".join(re.findall(r"^CFLAGS \+= (.*)", make, re.M)))
    units = sorted(p.relative_to(RM) for p in (RM / "src").rglob("*.c")
                   if "NV_RM_PRESSURE_TRACE" in p.read_text(errors="replace"))
    if not units or not flags:
        raise ValueError("Missing RM trace sources or compiler flags")
    text = subprocess.check_output(
        [cc, *flags, "-E", "-P", f"-DNV_RM_PRESSURE_TRACE={int(enabled)}", *units],
        cwd=RM, text=True)
    reports = {}
    for path, line, label in REPORT.findall(text):
        if label in reports:
            raise ValueError(f"Duplicate trace label: {label}")
        reports[label] = (Path(path).name, int(line))
    return reports


def rules(reports, group):
    selected = sorted(location for label, location in reports.items()
                      if group == "all" or label.startswith("PMA "))
    expected = 19 if group == "all" else 4
    if len(set(selected)) != expected or len(selected) != expected:
        raise ValueError(f"Expected {expected} distinct {group} sites; check RM sources and compiler")
    value = ",".join(f"{name}:{line}" for name, line in selected)
    header = RM / "../common/sdk/nvidia/inc/ctrl/ctrl0000/ctrl0000system.h"
    limit = re.search(r"^#define NV0000_CTRL_SYSTEM_DEBUG_RMMSG_SIZE\s+(\d+)", header.read_text(), re.M)
    if not limit or len(value.encode()) + 1 > int(limit[1]):
        raise ValueError("Cannot fit rules in the RM message buffer")
    return value


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cc", required=True, help="RM C compiler executable, e.g. gcc or clang")
    parser.add_argument("--group", choices=("pma", "all"), default="pma")
    args = parser.parse_args()
    print(rules(sites(args.cc, True), args.group))
