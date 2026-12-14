#!/usr/bin/env python3
"""
Adreno 850 matrix unit (MALU): VK_KHR_cooperative_matrix for Banners-AIO and the A8xx driver. Run from
the Mesa tree as the last step of either recipe (AIO: after one_fixes.py, a8xx_no_double_threadsize.py
and mr46926_d32s8_narrow.py; A8xx: after a850.py). The patch was made on the AIO tree; its hunks only
use context lines both trees have.

patches/one/malu/0001-*.patch (Banners-Turnip, own work): the encodings, lane layout and GPU state
were read from DriverLab recordings of the Qualcomm driver's cooperative matrix shaders on a
REDMAGIC 12 Pro; see docs/A850_MATRIX_UNIT.md. It only switches on for chip ID 0x44051431 (A850);
the code it adds runs only for shaders that use cooperative matrices.

Every patch must apply or already be in the tree; anything else stops the build.
"""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent / "malu"


def main():
    if not Path("src/freedreno/vulkan/tu_device.cc").is_file():
        sys.exit("malu.py: run from the Mesa source tree")
    patches = sorted(HERE.glob("*.patch"))
    if not patches:
        sys.exit("malu.py: no patches in patches/one/malu")
    for p in patches:
        if subprocess.run(["git", "apply", "--check", str(p)], capture_output=True).returncode == 0:
            subprocess.run(["git", "apply", "--whitespace=nowarn", str(p)], check=True)
            print(f"malu.py: {p.name}: applied")
        elif subprocess.run(["git", "apply", "-R", "--check", str(p)], capture_output=True).returncode == 0:
            print(f"malu.py: {p.name}: already in the tree")
        else:
            r = subprocess.run(["git", "apply", "--check", str(p)], capture_output=True, text=True)
            sys.exit(f"malu.py: {p.name} does not apply: {r.stderr.strip()}")
    print("malu.py: done")


main()
