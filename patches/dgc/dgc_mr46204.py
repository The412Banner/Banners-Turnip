#!/usr/bin/env python3
"""VK_EXT_device_generated_commands (DGC) on A7XX+ from Mesa MR 46204, for listed games only.

Mesa MR 46204 "tu: Implement VK_EXT_device_generated_commands on A7XX+" by Danil (open since
2026-11-11; supersedes Connor Abbott's MR 31388). Without DGC, vkd3d-proton drops the state changes
of D3D12 ExecuteIndirect command signatures, so GPU-driven renderers draw with the wrong data
(CONTROL Resonant: menus show, the world does not). Licence: MIT (Mesa).

mr46204.patch = the MR rebased onto our A8xx/AIO trees (six hunks resolved by hand: cmd->state.program
is a pointer, tu_flush_for_access takes the device, draw_wfm declared before use, the mesh-series
tu_draw_initiator keeps tu_primitive_topology(), the A850 indirect path calls tu_vs_params_offset).
Task/mesh are listed as DGC stages when mesh shaders are exposed, because vkd3d-proton only enables
DGC when every exposed stage is listed; mesh draws inside generated commands are not implemented.

Other games keep running exactly as before: the extension and its feature bit are only exposed when
the driconf option tu_banners_dgc is on (the games in _dgc_common.GAMES, or the environment variable
tu_banners_dgc=true). Does nothing once Mesa has its own DGC. If the patch no longer applies, the
tree is left untouched and the build goes on without DGC (GitHub warning in the log).
"""
import subprocess
import sys
from pathlib import Path

from _dgc_common import C_NAME, need_mesa, option_edits, warn, write_all

NAME = "dgc_mr46204.py"
need_mesa(NAME)
patch = Path(__file__).resolve().parent / "mr46204.patch"
if Path("src/freedreno/vulkan/tu_device_generated_commands.cc").exists():
    print(f"{NAME}: Mesa already has tu_device_generated_commands.cc - nothing to do")
    sys.exit(0)

opts = option_edits()
if opts is None:
    warn(NAME, "driconf files changed upstream (option anchor not found)")
base = ["patch", "-p1", "-N", "--fuzz=0", "--no-backup-if-mismatch", "-i", str(patch)]
dry = subprocess.run(base + ["--dry-run"], capture_output=True, text=True)
if dry.returncode != 0:
    print(dry.stdout[-3000:], end="")
    warn(NAME, "Mesa MR 46204 no longer applies to this Mesa (needs a rebase)")

DEV = Path("src/freedreno/vulkan/tu_device.cc")
r = subprocess.run(base, capture_output=True, text=True)
print(r.stdout, end="")
if r.returncode != 0:
    sys.exit(f"{NAME}: patch failed after a clean dry run (exit {r.returncode})")

ext_old = ".EXT_device_generated_commands = device->info->chip >= 7,"
ext_new = (".EXT_device_generated_commands = device->info->chip >= 7 &&\n"
           f"                                        device->instance->drirc.misc.{C_NAME},")
feat_old = "features->deviceGeneratedCommands = pdevice->info->chip >= 7;"
feat_new = ("features->deviceGeneratedCommands = pdevice->info->chip >= 7 &&\n"
            f"                                     pdevice->instance->drirc.misc.{C_NAME};")
d = DEV.read_text()
if d.count(ext_old) != 1 or d.count(feat_old) != 1:
    subprocess.run(base + ["-R"], capture_output=True, text=True)
    warn(NAME, "DGC extension/feature lines not found after the patch (gate not possible)")
d = d.replace(ext_old, ext_new, 1).replace(feat_old, feat_new, 1)
write_all(opts + [(DEV, d)])
print(f"{NAME}: VK_EXT_device_generated_commands added (Mesa MR 46204), on only with driconf tu_banners_dgc")
