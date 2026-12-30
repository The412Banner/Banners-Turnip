#!/usr/bin/env python3
"""
Fixes for the One driver, each limited to the GPUs it is meant for. Run from the Mesa tree
after one_gpu_gates.py.

All GPUs (generic code, no chip check):
  dd/tu/0001   barrier flushes kept at a suspended render pass chain
  dd/nir/0001  32-bit SSBO offset wrap
Android, all Adreno (u_gralloc and vk_android.c are only built for -Dplatforms=android):
  dd/scripts/add_aimapper_gralloc.py   IMapper5 gralloc backend
  dd/scripts/add_ubwc_swapchain_usage.py   UBWC swapchain buffers
A8xx only (code runs under CHIP >= A8XX, or edits A8xx entries):
  dd/lrz/0001, dd/fdl/0001, dd/scripts/a8xx_resolve_cr_cntl.py, a8xx_lrz_color_mask.py;
  apply_a8xx_cat4_rpt.py (A845 / A850 chip IDs only);
  chip IDs A829 0x44030A00, A845 0x44041430; disable_gmem on A810 and A829.
A850 only (chip ID 0x44051431): own device entry = the 3-slice A840 entry with the register values the
  Qualcomm driver writes on the A850 (patches/a850.py, shared with the A8xx driver); DD-Turnip A850 fixes
  a850_draw_param_sysvals.py (indirect draw parameters via VS input registers, replaces
  dd/tu/0004 which stays in the folder, not applied), dd/scripts/apply_a850_tex_query_half.py,
  apply_a850_mova_delay.py, apply_a850_dpacc_delay.py, apply_a850_cs_linear_subgroups.py,
  apply_a850_single_sample_interp.py.
A7xx gen1 only (A710, A720, A722, A725, A730): dd/scripts/apply_a7xx_gen1_quirks.py
A722 only: disable_gmem (GMEM gives CCU write page faults on A722 in every Turnip build).
Not applied: dd/scripts/a8xx_sp_hysteresis.py (VS / PS hysteresis as the Qualcomm driver). Measured on an
Adreno 830 (2026-11-05, Mesa 2008a72): DriverLab "card" scene 6 % slower with it, AIO 8 APIs no difference,
no known bug it fixes; Mesa does not set these registers outside its ray-tracing workaround.
Not applied since 2026-11-26: dd/scripts/process_heap_usage.py (memory budget counts the whole process).
Mesa has it since a5b7ecdf (MR 46620, "tu: Track heap budget across instances"): one shared budget per
GPU for the process (KGSL: one for all), and the script's anchors are gone.

DD-Turnip v1.6.0 additions (Droid-Deck/Drivers 1b1de9b5, ported 2026-12-13), applied after the A850 parts,
in DD's order, generic code unless noted:
  dd/tu/0003   release oversized command stream BOs on reset (#40, xlulx)
  dd/scripts/tu_serialized_retained_nir.py + dd/tu/0002   keep retained LTO NIR serialized (#38, xlulx)
  dd/tu/0004   map pipeline layout sets onto hardware slots (#55, maxjivi05)
  dd/tu/0005   A2 alpha precision, A8xx under KGSL only (run-time check) (#50, maxjivi05, from Igalia MR 45973)
  dd/tu/0006   device-local-only memory type for native Vulkan (#55, maxjivi05)
  dd/scripts/linux_gralloc_exports.py   DroidDeck compositor display buffers (#26 + #45, MaxsTechReview);
               Android and Linux builds only (DD's targets); needs DroidDeck's socket at run time
  dd/tu/0007 + dd/tu/0008   VK_EXT_descriptor_heap behind TU_EXPERIMENTAL=descriptor_heap (#56, Connor Abbott
               MR 45146 rebased + maxjivi05)
  dd/linux/0009   mesh setup shader with embedded samplers (#56, Connor Abbott); every build, because our
               mesh shader emulation (a8xx-winnative/0001) is in every build, not only Linux as in DD
  dd/linux/0008   KGSL GPU stays visible with VK_KHR_display (#53, maxjivi05); Linux and Wayland builds
  dd/linux/0007   DroidDeck game-frame acquire fences, opt-in (#48, Kurt Himebauch); Linux build only (its
               Wayland protocol edits clash with our banner_ahb_wsi.py on the Wayland build)
Which build this is: tag banner-wayland (build_turnip_wayland.sh) or banner-linux (build_turnip_linux.sh, also
found by its kgsl-drm-node change in tu_knl_kgsl.cc), else Android.

Every step must change the tree or find its change already in Mesa; anything else stops the
build. Sources and authors: dd/SOURCE.md.
"""
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DD = HERE / "dd"
DEVICES = Path("src/freedreno/common/freedreno_devices.py")

sys.path.insert(0, str(HERE.parent))
import a850  # noqa: E402  (patches/a850.py: the A850 parts, shared with the A8xx driver)


def die(msg):
    sys.exit(f"one_fixes.py: {msg}")


def run_patch(rel):
    p = DD / rel
    if subprocess.run(["git", "apply", "--check", str(p)], capture_output=True).returncode == 0:
        subprocess.run(["git", "apply", "--whitespace=nowarn", str(p)], check=True)
        print(f"  {rel}: applied")
    elif subprocess.run(["git", "apply", "-R", "--check", str(p)], capture_output=True).returncode == 0:
        print(f"  {rel}: already in Mesa")
    else:
        r = subprocess.run(["git", "apply", "--check", str(p)], capture_output=True, text=True)
        die(f"{rel} does not apply: {r.stderr.strip()}")


def without_null_guard():
    """Mesa 102f3da1 (MR 47819) skips empty sets in the function dd/tu/0004 rewrites; 0004 skips them itself
    (tu_pipeline_layout_has_set, slot_mask), and does not fit with those lines in between."""
    p = Path("src/freedreno/vulkan/tu_cmd_buffer.cc")
    s = p.read_text()
    old = """      struct tu_descriptor_set_layout *set_layout = layout->set[idx].layout;

      if (!set_layout)
         continue;

      descriptors_state->set_iova[idx] =
"""
    if s.count(old) == 1:
        p.write_text(s.replace(old, old.replace("      if (!set_layout)\n         continue;\n\n", "")))
        print("  Mesa's own check for empty sets: left to tu/0004")


def descriptor_heap():
    """dd/tu/0007, with the checks Mesa added next to it on 2026-12-30 (9ca6252b, f5f62247, 989328d5) set aside
    while it is applied and put back afterwards, together with what 0007 has to give back in those cases."""
    V = Path("src/freedreno/vulkan")
    pipe, shader = V / "tu_pipeline.cc", V / "tu_shader.cc"
    call = "                                        stage_info, &key, MESA_SHADER_COMPUTE);\n"
    check = "      if (!nir) {\n         result = VK_ERROR_OUT_OF_HOST_MEMORY;\n         goto fail;\n      }\n"
    freed = "         ralloc_free(nir_out[stage]);\n"
    null = "         nir_out[stage] = NULL;\n"
    p, s = pipe.read_text(), shader.read_text()
    has_check, has_null = p.count(call + check) == 1, s.count(freed + null) == 1
    if has_check:
        pipe.write_text(p.replace(call + check, call))
    if has_null:
        shader.write_text(s.replace(freed + null, freed))

    run_patch("tu/0007-tu-ext-descriptor-heap.patch")

    def back(path, old, new):
        t = path.read_text()
        if t.count(old) != 1:
            die(f"{path}: Mesa's check could not be put back")
        path.write_text(t.replace(old, new))

    if has_check:
        call = "stage_info, &key, &embedded_samplers,\n                                        MESA_SHADER_COMPUTE);\n"
        back(pipe, call, call + check.replace("         result =", "         vk_sampler_state_array_finish(&embedded_samplers);\n         result ="))
    if has_null:
        back(shader, freed, freed + null)
    # The new way out of tu_shader_create() ends a shader without tu_shader_destroy().
    end = "         const_cast<struct ir3_shader_variant *>(shader->safe_const_variant));\n   }\n   vk_pipeline_cache_object_finish(&shader->base);\n"
    if shader.read_text().count(end) == 1:
        put = """   for (unsigned i = 0; i < shader->embedded_sampler_count; i++) {
      if (shader->embedded_samplers[i])
         tu_embedded_sampler_heap_put(dev, shader->embedded_samplers[i]);
   }
"""
        back(shader, end, end.replace("   vk_pipeline", put + "   vk_pipeline"))
    if has_check or has_null:
        print("  tu/0007: Mesa's new checks kept")


def run_script(rel):
    r = subprocess.run([sys.executable, str(DD / rel)], capture_output=True, text=True)
    for line in (r.stdout + r.stderr).strip().splitlines():
        print(f"  {rel}: {line}")
    if r.returncode:
        die(f"{rel} failed")


def entry_block(content, anchor):
    """Text of the add_gpus() entry holding `anchor`: from the anchor to the next add_gpus(."""
    m = re.search(re.escape(anchor), content, re.IGNORECASE)
    if not m:
        die(f"entry {anchor!r} not found")
    start = content.rfind("add_gpus(", 0, m.start())
    end = content.find("add_gpus(", m.end())
    return start, (len(content) if end < 0 else end)


def set_disable_gmem(content, anchor, what):
    start, end = entry_block(content, anchor)
    block = content[start:end]
    if re.search(r"disable_gmem\s*=\s*True", block):
        print(f"  {what}: disable_gmem already on")
        return content
    if re.search(r"disable_gmem\s*=\s*False", block):
        block = re.sub(r"disable_gmem\s*=\s*False", "disable_gmem = True", block, count=1)
    elif "GPUProps(\n" in block:
        block = block.replace("GPUProps(\n", "GPUProps(\n            disable_gmem = True,\n", 1)
    else:
        n = block.count("[a7xx_base, a7xx_gen1],")
        if n != 1:
            die(f"{what}: no GPUProps to extend")
        block = block.replace("[a7xx_base, a7xx_gen1],",
                              "[a7xx_base, a7xx_gen1, GPUProps(disable_gmem = True)],")
    print(f"  {what}: disable_gmem = True")
    return content[:start] + block + content[end:]


def add_ids_before(content, anchor, ids, what):
    if all(re.search(rf"chip_id=0x{i}\b", content, re.IGNORECASE) for i, _ in ids):
        print(f"  {what}: already present")
        return content
    m = re.search(re.escape(anchor), content, re.IGNORECASE)
    if not m:
        die(f"{what}: anchor {anchor!r} not found")
    line_start = content.rfind("\n", 0, m.start()) + 1
    new = "".join(f'        GPUId(chip_id=0x{i}, name="Adreno (TM) {n}"),{" # KGSL" if not i.startswith("ffff") else ""}\n'
                  for i, n in ids if not re.search(rf"chip_id=0x{i}\b", content, re.IGNORECASE))
    print(f"  {what}: added")
    return content[:line_start] + new + content[line_start:]


def devices_edits():
    c = DEVICES.read_text()
    c = add_ids_before(c, 'GPUId(chip_id=0x44030a20, name="Adreno (TM) 829")',
                       [("44030A00", "829"), ("ffff44030A00", "829")], "A829 chip IDs 0x44030A00")
    # A845 rides on the 3-slice A840 entry (as DD-Turnip); the A850 gets its own entry.
    c = add_ids_before(c, 'GPUId(chip_id=0xffff44050A31, name="Adreno (TM) 840")',
                       [("44041430", "845")], "A845 KGSL chip ID")
    c = a850.add_a850_entry(c)
    c = set_disable_gmem(c, 'GPUId(chip_id=0xffff44010000, name="Adreno (TM) 810")', "A810")
    c = set_disable_gmem(c, 'GPUId(chip_id=0xffff44030a20, name="Adreno (TM) 829")', "A829")
    if not re.search(r"# BEGIN FD722_CUSTOM", c):
        die("FD722_CUSTOM entry (patches/a710-720.py) missing")
    c = set_disable_gmem(c, "GPUId(chip_id=0x43020100,", "A722")
    if len(re.findall(r"chip_id=0x43020100\b", c)) != 1:
        die("A722 chip ID 0x43020100 is in more than one entry")
    compile(c, str(DEVICES), "exec")
    DEVICES.write_text(c)


def build_kind():
    for tag, kind in (("banner-wayland", "wayland"), ("banner-linux", "linux")):
        if subprocess.run(["git", "rev-parse", "-q", "--verify", f"refs/tags/{tag}"],
                          capture_output=True).returncode == 0:
            return kind
    kgsl = Path("src/freedreno/vulkan/tu_knl_kgsl.cc")
    if kgsl.is_file() and "local_major = device->master_major" in kgsl.read_text():
        return "linux"
    return "android"


def dd_v160(kind):
    print(f"one_fixes.py: DD-Turnip v1.6.0 additions ({kind} build)")
    run_patch("tu/0003-tu-release-oversized-cs-bos-on-reset.patch")
    run_script("scripts/tu_serialized_retained_nir.py")
    run_patch("tu/0002-tu-keep-retained-lto-nir-serialized.patch")
    if kind in ("linux", "wayland"):
        run_patch("linux/0008-tu-kgsl-allow-khr-display.patch")
    without_null_guard()
    for rel in ("tu/0004-tu-map-pipeline-layout-sets-to-hardware-slots.patch",
                "tu/0005-tu-a8xx-a2-alpha-precision.patch",
                "tu/0006-tu-expose-device-local-only-memory-type.patch"):
        run_patch(rel)
    if kind in ("android", "linux"):
        run_script("scripts/linux_gralloc_exports.py")
    descriptor_heap()
    for rel in ("tu/0008-tu-64byte-ssbo-only-with-descriptor-heap.patch",
                "linux/0009-tu-mesh-setup-embedded-samplers.patch"):
        run_patch(rel)
    if kind == "linux":
        run_patch("linux/0007-dd-game-frame-acquire.patch")


def main():
    if not DEVICES.is_file():
        die("run from the Mesa source tree")
    for rel in ("tu/0001-tu-flush-before-suspended-render-pass-chain.patch",
                "nir/0001-nir-lower-explicit-io-keep-32bit-offset-wrap.patch"):
        run_patch(rel)
    run_script("scripts/add_aimapper_gralloc.py")
    run_script("scripts/add_ubwc_swapchain_usage.py")
    for rel in ("lrz/0001-tu-a8xx-lrz-reset-cntl-after-flush.patch",
                "fdl/0001-fdl-a8xx-buffer-num-elements.patch"):
        run_patch(rel)
    for rel in ("scripts/a8xx_resolve_cr_cntl.py",
                "scripts/a8xx_lrz_color_mask.py", "scripts/apply_a7xx_gen1_quirks.py"):
        run_script(rel)
    devices_edits()
    # cat4 workaround, DD-Turnip A850 fixes, A850 draw parameters (patches/a850.py).
    a850.apply_fixes()
    dd_v160(build_kind())
    print("one_fixes.py: done")


main()
