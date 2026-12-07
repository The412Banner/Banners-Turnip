#!/usr/bin/env python3
"""
Adreno 850 (chip ID 0x44051431) parts, shared by Banners-AIO (called from patches/one/one_fixes.py)
and the A8xx driver (EXTRA_SCRIPT). Run from the Mesa tree.

  - own device entry: the 3-slice A840 entry with the register values the Qualcomm driver writes on
    the A850 (PC_UNKNOWN_980B 0x00c00280, RB_BIN_FOVEAT_XY_FDM_OFFSET 0..5 = 0)
  - no category-4 repeat on A845 / A850 (one/dd/scripts/apply_a8xx_cat4_rpt.py, misakayuuki)
  - DD-Turnip A850 fixes, copied unchanged (one/dd/scripts/apply_a850_*.py: DeadmanDog #42,
    maxjivi05 #49; their tu/0004 indirect-draw workaround is not applied)
  - draw index / base vertex / base instance from VS input registers, as the Qualcomm driver
    (one/a850_draw_param_sysvals.py)

Every step must change the tree or find its change already there; anything else stops the build.
"""
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ONE = HERE / "one"
DD = ONE / "dd"
DEVICES = Path("src/freedreno/common/freedreno_devices.py")

DD_A850 = ("scripts/apply_a850_tex_query_half.py", "scripts/apply_a850_mova_delay.py",
           "scripts/apply_a850_dpacc_delay.py", "scripts/apply_a850_cs_linear_subgroups.py",
           "scripts/apply_a850_single_sample_interp.py")


def die(msg):
    sys.exit(f"a850.py: {msg}")


def entry_block(content, anchor):
    """Text of the add_gpus() entry holding `anchor`: from the anchor to the next add_gpus(."""
    m = re.search(re.escape(anchor), content, re.IGNORECASE)
    if not m:
        die(f"entry {anchor!r} not found")
    start = content.rfind("add_gpus(", 0, m.start())
    end = content.find("add_gpus(", m.end())
    return start, (len(content) if end < 0 else end)


A850_IDS = ('GPUId(chip_id=0xffff44051431, name="Adreno (TM) 850"),\n'
            '        GPUId(chip_id=0x44051431, name="Adreno (TM) 850"), # KGSL\n')
A850_REGS = """
# Adreno 850 (Banners-AIO): the 3-slice A840 entry with the register values the Qualcomm driver
# writes on the A850 (DriverLab recording, Red Magic 12 Pro, Qualcomm driver V@0891.9, 2026-12-07):
# PC_UNKNOWN_980B = 0x00c00280 (Mesa a8xx base: 0x00800280) and RB_BIN_FOVEAT_XY_FDM_OFFSET 0..5 = 0
# (the latter also in Mesa MR 45384, "freedreno: add basic device support for Adreno 850 and 845").
a850_raw_magic_regs = [
        [reg, 0x00c00280 if reg == A6XXRegs.REG_A8XX_PC_UNKNOWN_980B else val]
        for reg, val in a8xx_base_raw_magic_regs
    ] + [[A6XXRegs.REG_A8XX_RB_BIN_FOVEAT_XY_FDM_OFFSET + i, 0x00000000] for i in range(6)]

"""


def add_a850_entry(content):
    """A850 gets its own entry: a copy of the 3-slice A840 entry with a850_raw_magic_regs."""
    if re.search(r"chip_id=0x(ffff)?44051431\b", content, re.IGNORECASE):
        print("  A850 entry: Mesa already lists the A850, kept as it is")
        return content
    anchor = 'GPUId(chip_id=0xffff44050A31, name="Adreno (TM) 840"),\n'
    start, end = entry_block(content, anchor)
    block = content[start:end]
    close = block.rfind("))")
    if close < 0:
        die("A850 entry: end of the A840 entry not found")
    block = block[:close + 2] + "\n"
    new = block.replace(anchor, A850_IDS, 1)
    if new == block or new.count("raw_magic_regs = a8xx_base_raw_magic_regs,") != 1:
        die("A850 entry: A840 entry layout changed")
    new = new.replace("raw_magic_regs = a8xx_base_raw_magic_regs,", "raw_magic_regs = a850_raw_magic_regs,")
    at = start + close + 2 + 1
    print("  A850 entry: added (A840 3-slice copy, PC_UNKNOWN_980B 0x00c00280, RB FDM offsets 0)")
    return content[:at] + A850_REGS + new + content[at:]



def run(path, label):
    r = subprocess.run([sys.executable, str(path)], capture_output=True, text=True)
    for line in (r.stdout + r.stderr).strip().splitlines():
        print(f"  {label}: {line}")
    if r.returncode:
        die(f"{label} failed")


def apply_fixes():
    """cat4 workaround, DD-Turnip A850 fixes, then the draw-parameter fix (all keyed on the chip
    ID at run time)."""
    run(DD / "scripts/apply_a8xx_cat4_rpt.py", "scripts/apply_a8xx_cat4_rpt.py")
    for rel in DD_A850:
        run(DD / rel, rel)
    run(ONE / "a850_draw_param_sysvals.py", "a850_draw_param_sysvals.py")


def main():
    if not DEVICES.is_file():
        die("run from the Mesa source tree")
    c = add_a850_entry(DEVICES.read_text())
    compile(c, str(DEVICES), "exec")
    DEVICES.write_text(c)
    apply_fixes()
    print("a850.py: done")


if __name__ == "__main__":
    main()
