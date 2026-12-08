#!/usr/bin/env python3
"""Adreno 830 Cyberpunk 2077 GPU hang workaround (Mesa issue #17166). See patches/a830-indexed-split/SOURCE.

Run from the Mesa tree, after the other A8xx patches. Does nothing once Mesa has its own version
(any name from the fix, or a vkCmdDrawIndexed that already splits draws, for a renamed one).
Exits 1 if any part does not land, so no driver ships half of it.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PATCH = os.path.join(HERE, "a830-indexed-split", "0001-tu-split-large-indexed-draws-for-Cyberpunk-2077.patch")
DEV_INFO = "src/freedreno/common/freedreno_dev_info.h"
CONF = "src/freedreno/vulkan/00-turnip-defaults.conf"
TAG = "a830_indexed_draw_split.py"


def fail(msg):
    print(f"{TAG}: {msg}", file=sys.stderr)
    sys.exit(1)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def write(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


# Mesa already has the fix, maybe renamed: any name from it, or a vkCmdDrawIndexed that already
# waits for idle or sends more than one draw packet. Then the build goes on without this script.
UPSTREAM_MARKERS = ("indexed_draw_split", "split_indexed", "indexed_draw_chunk", "draw_can_split")
FIX_FILES = [DEV_INFO, CONF, "src/freedreno/common/freedreno_devices.py", "src/freedreno/vulkan/tu_cmd_buffer.cc",
             "src/freedreno/vulkan/tu_device.cc", "src/freedreno/vulkan/tu_device.h", "src/freedreno/vulkan/tu_drirc_gen.py"]
found = sorted({f"{p} ({m})" for p in FIX_FILES for m in UPSTREAM_MARKERS if m in read(p)})
body = read("src/freedreno/vulkan/tu_cmd_buffer.cc").partition(
    "\ntu_CmdDrawIndexed(VkCommandBuffer commandBuffer,")[2].partition("\n}\n")[0]
if "CP_WAIT_FOR_IDLE" in body or body.count("CP_DRAW_INDX_OFFSET") > 1:
    found.append("src/freedreno/vulkan/tu_cmd_buffer.cc (vkCmdDrawIndexed already splits draws)")
if found:
    print(f"{TAG}: Mesa already has an indexed-draw split (issue #17166) - nothing to do: " + ", ".join(found))
    sys.exit(0)

# 1. The six files that match our tree exactly (offsets allowed, no fuzz).
excl = ["--exclude=" + DEV_INFO, "--exclude=" + CONF]
if subprocess.run(["git", "apply", "--check"] + excl + [PATCH]).returncode != 0:
    fail("patch does not apply to this Mesa tree (git apply --check failed)")
subprocess.run(["git", "apply"] + excl + [PATCH], check=True)

# 2. freedreno_dev_info.h: the new GPU property goes last in the props struct.
s = read(DEV_INFO)
anchor = "\n   } props;\n"
if s.count(anchor) != 1:
    fail(f"expected one '}} props;' in {DEV_INFO}, found {s.count(anchor)}")
s = s.replace(anchor,
              "\n\n      /* Long indexed triangle-list draws can hang Adreno 830. */\n"
              "      bool has_indexed_draw_split_quirk;\n   } props;\n", 1)
write(DEV_INFO, s)

# 3. 00-turnip-defaults.conf: the Cyberpunk entry goes last in the turnip device section.
c = read(CONF)
anchor = "    </device>\n</driconf>"
if c.count(anchor) != 1:
    fail(f"expected one '</device></driconf>' end in {CONF}, found {c.count(anchor)}")
entry = ('        <application name="Cyberpunk 2077" '
         'application_name_match="^[Cc][Yy][Bb][Ee][Rr][Pp][Uu][Nn][Kk]2077[.][Ee][Xx][Ee]$">\n'
         '            <!-- Long indexed triangle lists can hang Adreno 830. -->\n'
         '            <option name="tu_split_indexed_draws" value="true" />\n'
         '        </application>\n')
write(CONF, c.replace(anchor, entry + anchor, 1))

# 4. Every piece must be in the tree.
checks = {
    DEV_INFO: "bool has_indexed_draw_split_quirk;",
    "src/freedreno/common/freedreno_devices.py": "GPUProps(has_indexed_draw_split_quirk = True)",
    "src/freedreno/ir3/ir3_compiler_nir.c": "so->has_no_side_effects = !ctx->s->info.writes_memory;\n\n   if (so->type == MESA_SHADER_FRAGMENT)",
    CONF: 'name="tu_split_indexed_draws" value="true"',
    "src/freedreno/vulkan/tu_cmd_buffer.cc": "tu_indexed_draw_can_split<CHIP>(cmd, indexCount, instanceCount)",
    "src/freedreno/vulkan/tu_device.cc": "TU_DIAGNOSTIC_SPLIT_INDEXED",
    "src/freedreno/vulkan/tu_device.h": "uint32_t indexed_draw_chunk;",
    "src/freedreno/vulkan/tu_drirc_gen.py": 'B("tu_split_indexed_draws"',
}
for path, needle in checks.items():
    if needle not in read(path):
        fail(f"{path}: missing after patching: {needle!r}")
q = read("src/freedreno/common/freedreno_devices.py")
i = q.find("GPUProps(has_indexed_draw_split_quirk = True)")
if 'name="Adreno (TM) 830")' not in q[max(0, i - 900):i]:
    fail("the quirk did not land on the Adreno 830 device entry")
print(f"{TAG}: Adreno 830 indexed-draw split added (Cyberpunk 2077 only, by driconf)")
