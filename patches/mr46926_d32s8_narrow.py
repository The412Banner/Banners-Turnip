#!/usr/bin/env python3
"""Mesa MR 46926 (Danylo Piliaiev, open since 2026-11-30): "tu/a6xx: Narrow further D32S8
EARLY_Z_LATE_Z workaround to not lose perf". A6xx only (the code is under CHIP == A6XX).

Mesa MR 41858 forces LATE_Z on A6xx for D32S8 depth when the fragment shader can discard,
because the A630 / A650 hang with EARLY_Z_LATE_Z there. That cost enough speed that other Turnip
builds removed the workaround. The MR author found by fuzzing the draw state that the hang needs
the stencil test on too, so the MR forces LATE_Z only then. This script makes the same one-line
change.

Drivers: Standard and Banners-AIO (the ones that run on A6xx). Run from the Mesa source root.
Once Mesa has the MR (or no longer has the workaround), it changes nothing and says "nothing to do".
"""
import sys
from pathlib import Path

NAME = "mr46926_d32s8_narrow.py"
p = Path("src/freedreno/vulkan/tu_cmd_buffer.cc")
try:
    s = p.read_text()
except FileNotFoundError:
    sys.exit(f"{NAME}: {p} not found (run from the Mesa tree)")

OLD = ("   /* A630/A650 hangs with this combination of states. */\n"
       "   if (CHIP == A6XX && zmode == A6XX_EARLY_Z_LATE_Z && depth_format == VK_FORMAT_D32_SFLOAT_S8_UINT &&\n"
       "       fs_kill_fragments)\n"
       "      zmode = A6XX_LATE_Z;\n")
NEW = ("   /* A630/A650 hangs with this combination of states. From fuzz testing only draws with stencil test enabled\n"
       "    * need LATE_Z.\n"
       "    */\n"
       "   if (CHIP == A6XX && zmode == A6XX_EARLY_Z_LATE_Z && depth_format == VK_FORMAT_D32_SFLOAT_S8_UINT &&\n"
       "       fs_kill_fragments && stencil_test_enable)\n"
       "      zmode = A6XX_LATE_Z;\n")
MR_FORM = "fs_kill_fragments && stencil_test_enable)\n      zmode = A6XX_LATE_Z;"

n = s.count(OLD)
if n == 1:
    s = s.replace(OLD, NEW, 1)
    p.write_text(s)
    if s.count(NEW) != 1:
        sys.exit(f"{NAME}: change did not land")
    print(f"{NAME}: A6xx D32S8 LATE_Z workaround now only with stencil test on (Mesa MR 46926)")
elif n == 0 and MR_FORM in s:
    print(f"{NAME}: Mesa already has MR 46926 (nothing to do)")
elif n == 0 and "A630/A650 hangs" not in s and "depth_format == VK_FORMAT_D32_SFLOAT_S8_UINT &&\n       fs_kill_fragments" not in s:
    print(f"{NAME}: Mesa no longer has the D32S8 LATE_Z workaround (nothing to do)")
else:
    sys.exit(f"{NAME}: the D32S8 workaround in {p} changed upstream ({n} exact matches); "
             "rebase this script onto it, or drop it if Mesa merged an equivalent fix")
