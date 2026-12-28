#!/usr/bin/env python3
"""
Adreno 850 (chip ID 0x44051431) parts, shared by Banners-AIO (called from patches/one/one_fixes.py)
and the A8xx driver (EXTRA_SCRIPT). Run from the Mesa tree.

  - own device entry (A850_ENTRY): every value with its source (KGSL on the phone, the Qualcomm
    driver's recordings and limits, measurements, Mesa MR 45384 as second source)
  - no category-4 repeat on A845 / A850 (one/dd/scripts/apply_a8xx_cat4_rpt.py, misakayuuki)
  - DD-Turnip A850 fixes, copied unchanged (one/dd/scripts/apply_a850_*.py: DeadmanDog #42,
    maxjivi05 #49; their tu/0004 indirect-draw workaround is not applied)
  - draw index / base vertex / base instance from VS input registers, as the Qualcomm driver
    (one/a850_draw_param_sysvals.py)
  - sample positions (rgetpos) through half registers (one/a850_sample_pos_half.py)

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


A850_ENTRY = """
# Adreno 850 (Banners-AIO): its own entry. Every value has its source next to it:
#   K  = KGSL on the A850 (Red Magic 12 Pro, kernel qcom,adreno-gpu-gen8-11-1, read 2026-12-14)
#   Q  = the Qualcomm driver on the same phone (DriverLab recordings / reported Vulkan limits,
#        Qualcomm driver V@0891.9)
#   T  = measured on the phone (DriverLab speed scenes, GPU held at 1126 MHz)
#   MR = Mesa MR 45384 "freedreno: add basic device support for Adreno 850 and 845" (Qualcomm),
#        used only where K/Q/T give no answer
a850_raw_magic_regs = [
        # Q: PC_UNKNOWN_980B 0x00c00280 (Mesa a8xx base: 0x00800280); the rest as a8xx base
        [reg, 0x00c00280 if reg == A6XXRegs.REG_A8XX_PC_UNKNOWN_980B else val]
        for reg, val in a8xx_base_raw_magic_regs
    ] + [
        # Q + MR: RB_BIN_FOVEAT_XY_FDM_OFFSET 0..5 = 0
        [A6XXRegs.REG_A8XX_RB_BIN_FOVEAT_XY_FDM_OFFSET + i, 0x00000000] for i in range(6)]

a8xx_850 = GPUProps(
        shading_rate_matches_vk = True,           # MR
        # VPC buffer sizes per CCU, Q: VPC/PC_ATTR_BUF_GMEM_SIZE and VPC/PC_POS_BUF_GMEM_SIZE as the
        # Qualcomm driver writes them (sysmem passes 0x20000 / 0x10000, GMEM passes 0xc000 / 0x6000);
        # BV position buffer: Q writes the same values Turnip does
        sysmem_vpc_attr_buf_size = 128 * 1024,
        sysmem_vpc_pos_buf_size = 64 * 1024,
        sysmem_vpc_bv_pos_buf_size = 32 * 1024,
        gmem_vpc_attr_buf_size = 48 * 1024,
        gmem_vpc_pos_buf_size = 24 * 1024,
        gmem_vpc_bv_pos_buf_size = 32 * 1024,
)

add_gpus([
        GPUId(chip_id=0xffff44051431, name="Adreno (TM) 850"),
        GPUId(chip_id=0x44051431, name="Adreno (TM) 850"), # K: DEVICE_INFO chip_id
    ], A6xxGPUInfo(
        CHIP.A8XX,
        # MR: the same feature sets (a8xx_gen2 = register file, CCU split and sizes; Q writes the
        # same sysmem CCU split: color FULL, 6 x 128 KiB at 0x1038000..0x10f8000)
        [a7xx_base, a7xx_gen3, a8xx_base, a8xx_gen2, a8xx_850],
        gmem_size = 18 * 1024 * 1024,             # K: DEVICE_INFO gmem_sizebytes 18874368
        num_ccu = 6,                              # Q: 6 x 128 KiB color CCU (sysmem layout); MR
        num_slices = 3,                           # MR (K: 3 x 3 GPU temperature sensors)
        tile_align_w = 96,                        # Q: bins 96x32, 192x128
        tile_align_h = 32,                        # Q
        tile_max_w = 16416,                       # MR
        tile_max_h = 16384,                       # MR (Q: maxFramebufferHeight 16384)
        num_vsc_pipes = 32,                       # MR
        cs_shared_mem_size = 32 * 1024,           # Q: maxComputeSharedMemorySize 32768
        wave_granularity = 2,                     # MR
        fibers_per_sp = 128 * 2 * 16,             # MR
        # max_waves / max_wg_waves: default (MR does not set them); T: 16 and 32 measured the same
        # (9 DriverLab scenes, within 1 %); max_wg_waves 16 = Q maxComputeWorkGroupInvocations 1024 / 64
        raw_magic_regs = a850_raw_magic_regs,
    ))

"""

NEEDED = ("a7xx_base = GPUProps(", "a7xx_gen3 = GPUProps(", "a8xx_base = GPUProps(",
          "a8xx_gen2 = GPUProps(", "a8xx_base_raw_magic_regs = [", "REG_A8XX_PC_UNKNOWN_980B")


def add_a850_entry(content):
    """A850 gets its own entry (A850_ENTRY), placed after Mesa's A840 entry."""
    if re.search(r"chip_id=0x(ffff)?44051431\b", content, re.IGNORECASE):
        print("  A850 entry: Mesa already lists the A850, kept as it is")
        return content
    for name in NEEDED:
        if name not in content:
            die(f"A850 entry: {name!r} not in freedreno_devices.py")
    anchor = 'GPUId(chip_id=0xffff44050A31, name="Adreno (TM) 840"),\n'
    start, end = entry_block(content, anchor)
    close = content[start:end].rfind("))")
    if close < 0:
        die("A850 entry: end of the A840 entry not found")
    at = start + close + 2 + 1
    print("  A850 entry: added (own entry, sources K/Q/T/MR in the comments)")
    return content[:at] + A850_ENTRY + content[at:]



def run(path, label):
    r = subprocess.run([sys.executable, str(path)], capture_output=True, text=True)
    for line in (r.stdout + r.stderr).strip().splitlines():
        print(f"  {label}: {line}")
    if r.returncode:
        die(f"{label} failed")


def apply_fixes():
    """cat4 workaround, DD-Turnip A850 fixes, then the draw-parameter and sample-position fixes (all
    keyed on the chip ID at run time)."""
    run(DD / "scripts/apply_a8xx_cat4_rpt.py", "scripts/apply_a8xx_cat4_rpt.py")
    for rel in DD_A850:
        run(DD / rel, rel)
    run(ONE / "a850_draw_param_sysvals.py", "a850_draw_param_sysvals.py")
    run(ONE / "a850_sample_pos_half.py", "a850_sample_pos_half.py")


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
