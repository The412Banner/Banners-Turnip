#!/usr/bin/env python3
"""A name for how this build of Turnip makes shaders: shader_id.py BUILD_DIR SOURCE_DIR OBJCOPY [LIST]

Turnip gives finished shaders the build id of the whole library, so every new build throws all of them
away, also when nothing that makes shaders has changed. This looks at the compiled code itself instead:
the objects of the library, without those that only draw, wait, show or talk to the kernel. The same code
there means the same shaders; compiler flags, headers, generated tables and our own patches are all in it.
What is not known to be harmless counts. The result goes into Mesa's own option tu-build-id.
LIST gets a line for each part, to see what has changed between two builds.
"""
import hashlib, os, re, struct, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

build, source, objcopy = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]

# Folders and files that take no part in making a shader or in how it is stored.
HARMLESS_DIR = re.compile(r"^src/(vulkan/wsi|vulkan/util|vulkan/rmv|android_stub|c11|x11|loader|egl|mapi|gallium|freedreno/(drm|fdl|perfcntrs|decode|ds|afuc|rnn|rddecompiler|computerator))/")
HARMLESS_TU = re.compile(r"^(layers_)?tu_(rmv_layer|acceleration_structure|autotune|buffer|buffer_view|clear_blit|cmd_buffer|cs|cs_breadcrumbs|device|dynamic_rendering|event|image|knl\w*|query_pool|queue|rmv|suballoc|subsampled_image|tile_config|tracepoints\w*|entrypoints|wsi|android|perfetto)\.(c|cc)\.o$")
HARMLESS_VK = re.compile(r"^(meson-generated_\.\._)?vk_(acceleration_structure|android|blit|buffer|buffer_view|clear|cmd_\w+|command_\w+|common_\w+|copy|debug_\w+|deferred_operation|device|device_memory|dispatch_\w+|drm_\w+|enum_\w+|extensions|fence|framebuffer|image|instance|log|meta\w*|object|physical_device\w*|query_pool|queue|rmv\w*|semaphore|sync\w*|texcompress\w*|trampolines|video\w*|win32\w*)\.(c|cc)\.o$")
# Of the large toolbox only what computes values or stores them.
UTIL = re.compile(r"(blob|half_float|softfloat|double|fast_idiv|rounding|format|u_math|bitscan|float\w*|sha1|blake3|u_printf|lut|dxsc)", re.I)

# Only the name of the driver and of the chip as other programs see them; the Mesa commit is in it.
NAMES = {"freedreno_uuid.c.o"}

def counts(path):
    d, name = str(path.parent) + "/", path.name.split("meson-generated_.._")[-1]
    top = re.sub(r"[^/]*\.p/$", "", d)
    if HARMLESS_DIR.match(top) or name in NAMES: return False
    if top.startswith("src/freedreno/vulkan/"): return not HARMLESS_TU.match(name)
    if top.startswith("src/vulkan/"): return not HARMLESS_VK.match(name)
    if top.startswith("src/util/"): return bool(UTIL.search(name))
    return True

def for_the_phone(f):
    h = open(f, "rb").read(20)
    return h[:4] == b"\x7fELF" and struct.unpack("<H", h[18:20])[0] == 183

def digest(f):
    with tempfile.NamedTemporaryFile() as t:
        subprocess.run([objcopy, "--strip-debug", "--remove-section=.comment", str(f), t.name], check=True)
        return hashlib.sha256(Path(t.name).read_bytes()).hexdigest()

objects = sorted(p for p in (f.relative_to(build) for f in build.rglob("*.o")) if for_the_phone(build / p) and counts(p))
groups = {}
with ThreadPoolExecutor(os.cpu_count()) as pool:
    lines = [f"{h[:16]} {p}" for p, h in zip(objects, pool.map(lambda p: digest(build / p), objects))]
# Its object names the Mesa commit. Here stands which way the compiler is set up.
lines.append(hashlib.sha256((source / "src/freedreno/vulkan/tu_device.cc").read_bytes()).hexdigest()[:16] + " tu_device.cc (text)")
for need in ("ir3_compiler_nir", "ir3_ra", "tu_shader.cc", "tu_pipeline.cc", "nir_opt_algebraic", "spirv_to_nir", "freedreno_dev_info", "vk_pipeline"):
    if not any(need in l for l in lines): sys.exit(f"shader_id: no {need} among {len(lines)} parts; has Mesa moved it?")
if len(sys.argv) > 4: Path(sys.argv[4]).write_text("\n".join(lines) + "\n")
print(f"shader_id: {len(lines)} parts", file=sys.stderr)
print(hashlib.sha1("\n".join(lines).encode()).hexdigest())
