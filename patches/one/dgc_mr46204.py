#!/usr/bin/env python3
"""TEST BUILD ONLY: VK_EXT_device_generated_commands (DGC) for Turnip, from Mesa MR 46204.

Mesa MR 46204 "tu: Implement VK_EXT_device_generated_commands on A7XX+" (Danil, open since
2026-11-11; supersedes Connor Abbott's MR 31388). Without DGC, vkd3d-proton drops the state
changes of D3D12 ExecuteIndirect command signatures (root constants, vertex/index buffer views),
so GPU-driven renderers draw with the wrong data (CONTROL Resonant: menus show, the world does not).

patches/one/dgc/mr46204_on_aio.patch is the MR (head 00e4c54f, base Mesa 20c49e74) rebased by hand
onto the Banners-AIO tree (Mesa 5ab55e48 + the full AIO recipe): six hunks resolved for upstream
changes since the MR base (cmd->state.program is a pointer now, tu_flush_for_access takes the
device, draw_wfm declared before use), tu_draw_initiator keeps tu_primitive_topology() for the
mesh series, our A850 indirect path calls tu_vs_params_offset(cmd). One test-only change: the
task/mesh stages are listed as DGC stages when mesh shaders are exposed (A8xx), because
vkd3d-proton only enables DGC when every exposed stage is listed; mesh draws in generated
commands are NOT implemented. Licence: MIT (Mesa).

Applied LAST in the Banners-AIO recipe, from the Mesa source root, with no fuzz: any change in
the recipe or Mesa makes it fail loudly instead of building something half-applied.
"""
import subprocess
import sys
from pathlib import Path

NAME = "dgc_mr46204.py"
here = Path(__file__).resolve().parent
patch = here / "dgc" / "mr46204_on_aio.patch"
if not Path("src/freedreno/vulkan/tu_device.cc").is_file():
    sys.exit(f"{NAME}: run from the Mesa tree")
if Path("src/freedreno/vulkan/tu_device_generated_commands.cc").exists():
    print(f"{NAME}: Mesa already has tu_device_generated_commands.cc - nothing to do")
    sys.exit(0)
r = subprocess.run(["patch", "-p1", "-N", "--fuzz=0", "--no-backup-if-mismatch", "-i", str(patch)],
                   capture_output=True, text=True)
print(r.stdout, end="")
print(r.stderr, end="", file=sys.stderr)
if r.returncode != 0:
    sys.exit(f"{NAME}: the DGC patch did not apply cleanly (patch exit {r.returncode})")
dev = Path("src/freedreno/vulkan/tu_device.cc").read_text()
if ".EXT_device_generated_commands = device->info->chip >= 7" not in dev:
    sys.exit(f"{NAME}: DGC extension line missing after the patch")
print(f"{NAME}: VK_EXT_device_generated_commands added (Mesa MR 46204, test build)")
