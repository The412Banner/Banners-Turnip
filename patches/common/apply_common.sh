#!/usr/bin/env bash
# Patches every leg ships - Android, Wayland, Linux, perf. Run from the Mesa tree:
# apply_common.sh <mesa-dir>. Any patch that does not apply, or whose result is not in the tree
# afterwards, fails the build: a driver without the fix must not be zipped. When Mesa upstream
# carries a fix, delete the patch here (see SOURCE). Our two KGSL fixes went upstream in Mesa MR 44838
# (2026-10-08), so this script now only asserts that Mesa still has them.
set -eu
cd "${1:?usage: apply_common.sh <mesa-dir>}"
here="$(cd "$(dirname "$0")" && pwd)"

# Max's WinNative series (patches/a8xx-winnative/0001-0005: mesh shaders, wave32, A8xx hang fixes)
# and DroidDeck's shuffle fix (patches/a8xx-dd/0006) go on the A8xx driver only. Mesh shaders and wave32 also switch on for A7xx (and wave32 for
# A6xx gen4), where they can steer DX12 games onto slower emulated paths, so the A6xx/A7xx drivers
# carry no patches at all. The A8xx driver is the one whose EXTRA_PATCH is the gen8 stack.
a8xx=0
case "${EXTRA_PATCH:-}" in *a8xx_gen8*) a8xx=1 ;; esac
series=()
if [ "$a8xx" = 1 ]; then
	series+=("$here"/../a8xx-winnative/0*.patch)
	[ "$(ls "$here"/../a8xx-winnative/0*.patch | wc -l)" = 5 ] \
		|| { echo "[common] expected 5 patches in a8xx-winnative/" >&2; exit 1; }
	# DroidDeck's shuffle fix (patches/a8xx-dd/SOURCE), after Max's series: 0006 builds on his 0002.
	# Their 0007 (descriptor pool alignment) was dropped 2026-11-20: Mesa has the fix since cd38201df6.
	series+=("$here"/../a8xx-dd/0*.patch)
	[ "$(ls "$here"/../a8xx-dd/0*.patch | wc -l)" = 1 ] \
		|| { echo "[common] expected 1 patch in a8xx-dd/" >&2; exit 1; }
fi
echo "[common] driver: $([ "$a8xx" = 1 ] && echo "A8xx (Max's series)" || echo "A6xx/A7xx (no patches: both KGSL fixes are in Mesa)")"

for p in ${series[@]+"${series[@]}"}; do
	echo "[common] applying $(basename "$p")"
	rc=0
	out="$(patch -p1 -N --fuzz=3 --no-backup-if-mismatch < "$p" 2>&1)" || rc=$?
	echo "$out" | sed 's/^/    /'
	[ "$rc" = 0 ] || { echo "[common] $(basename "$p") did not apply cleanly (patch exit $rc) - rebase it onto this Mesa, or drop it if upstream has the fix" >&2; exit 1; }
done

# Mesa 7f2a03c1 (2026-12-22) made tu6_emit_vs_params a template on the chip; winnative/0001 (mesh
# draws, tu_mesh_draw<CHIP>) still calls it the old way, which applies but does not compile.
cmdbuf=src/freedreno/vulkan/tu_cmd_buffer.cc
if [ "$a8xx" = 1 ] && grep -q "tu6_emit_vs_params<CHIP>(" "$cmdbuf"; then
	sed -i 's/tu6_emit_vs_params(cmd, NULL, 0, 0, 0);/tu6_emit_vs_params<CHIP>(cmd, NULL, 0, 0, 0);/' "$cmdbuf"
	! grep -q "tu6_emit_vs_params(cmd," "$cmdbuf" \
		|| { echo "[common] a call of tu6_emit_vs_params without <CHIP> is left in $cmdbuf" >&2; exit 1; }
fi

# Every driver: Mesa MR 46551 (A8xx VPC cache group typos from d6007622); see the script.
python3 "$here/mr46551_vpc_typos.py" || { echo "[common] mr46551_vpc_typos.py failed" >&2; exit 1; }
# Every driver: F1 2020 was ended for a compute shader that fits; see the script.
python3 "$here/barrier_waves_late.py" || { echo "[common] barrier_waves_late.py failed" >&2; exit 1; }

# Assert the tree rather than trust the patches.
# kgsl_syncobj_merge: Mesa carries the fix since 1da50a1b (MR 44838, 2026-10-08), which rewrote the
# function around a tu_device parameter. A tree without it is older than this script supports.
grep -q "kgsl_syncobj_merge(struct tu_device \*device" src/freedreno/vulkan/tu_knl_kgsl.cc \
	|| { echo "[common] Mesa lacks the upstream kgsl_syncobj_merge fix (MR 44838); this Mesa is too old" >&2; exit 1; }
if [ "$a8xx" = 1 ]; then
	[ -f src/freedreno/vulkan/tu_mesh.cc ] && grep -q "EXT_mesh_shader = tu_has_mesh_shader(device)" src/freedreno/vulkan/tu_device.cc \
		|| { echo "[common] winnative/0001 (mesh shaders) did not reach tu_mesh.cc / tu_device.cc" >&2; exit 1; }
	grep -q "tu_mesh.cc" src/freedreno/vulkan/meson.build \
		|| { echo "[common] winnative/0001 (mesh shaders) did not reach meson.build" >&2; exit 1; }
	grep -q "HALF_SUBGROUP_SIZE 32" src/freedreno/ir3/ir3_lower_subgroups.c \
		|| { echo "[common] winnative/0002 (wave32 subgroups) did not reach ir3_lower_subgroups.c" >&2; exit 1; }
	grep -q "cube_coord_hang_quirk = True" src/freedreno/common/freedreno_devices.py \
		|| { echo "[common] winnative/0003 (cube-coord sanitize) did not reach freedreno_devices.py" >&2; exit 1; }
	# The props field must close the props struct. With fuzz, patch once put it inside a comment
	# further up (Mesa 4a8bf17d added has_fs_wave_pair_mode at the end), which only broke the compile.
	python3 - <<'PY' || { echo "[common] winnative/0003: bool cube_coord_hang_quirk; is not the last field of props in freedreno_dev_info.h - rebase its hunk" >&2; exit 1; }
import sys
s = open("src/freedreno/common/freedreno_dev_info.h").read()
sys.exit(0 if s.count("cube_coord_hang_quirk;") == 1 and "      bool cube_coord_hang_quirk;\n   } props;\n" in s else 1)
PY
	grep -q "SP_GFX_BINDLESS_INVALIDATE" src/freedreno/vulkan/tu_cmd_buffer.h \
		|| { echo "[common] winnative/0004 (bindless invalidate) did not reach tu_cmd_buffer.h" >&2; exit 1; }
	grep -q "KGSL_MEMFLAGS_VBO" src/freedreno/vulkan/tu_knl_kgsl.cc \
		|| { echo "[common] winnative/0005 (IB VBO alias) did not reach tu_knl_kgsl.cc" >&2; exit 1; }
	grep -q "make_shuffle_mixed" src/freedreno/ir3/ir3_lower_subgroups.c \
		|| { echo "[common] a8xx-dd/0006 (shuffle broadcast) did not reach ir3_lower_subgroups.c" >&2; exit 1; }
	# Descriptor set alignment after vkResetDescriptorPool: Mesa carries the fix since cd38201df6
	# (MR 46498, 2026-11-19), which replaced our a8xx-dd/0007.
	grep -q "tu_descriptor_pool_heap_init" src/freedreno/vulkan/tu_descriptor_set.cc \
		|| { echo "[common] Mesa lacks the upstream descriptor set alignment fix (cd38201df6, MR 46498; was a8xx-dd/0007); this Mesa is too old" >&2; exit 1; }
else
	[ ! -f src/freedreno/vulkan/tu_mesh.cc ] \
		|| { echo "[common] Max's mesh patch reached a non-A8xx driver" >&2; exit 1; }
fi
# Zero-timeout polls: Mesa carries the fix since e984ef29 (MR 44838, 2026-10-08): a zero timeout
# reads the retired timestamp (kgsl_poll_timestamp) instead of reaching the wait ioctl.
grep -q "return kgsl_poll_timestamp(device, context_id, timestamp);" src/freedreno/vulkan/tu_knl_kgsl.cc \
	|| { echo "[common] Mesa lacks the upstream zero-timeout poll fix (MR 44838); this Mesa is too old" >&2; exit 1; }

# MIO: Memories in Orbit reads a 650 MB mesh buffer through 512 MiB + 138 MiB storage-buffer views.
# A7xx caps SSBO ranges at 128 MiB unless tu_enable_ssbo_emulation is on, so most level geometry is
# missing (proven on Adreno 750 with the same save, 2026-11-03). Mesa's conf has no entry for it yet;
# vkd3d-proton reports the exe name as the application name. The option is ignored outside A7xx.
conf=src/freedreno/vulkan/00-turnip-defaults.conf
if ! grep -q 'application_name_match="^mio\\.exe$"' "$conf"; then
	python3 - "$conf" <<'PY'
import sys
p = sys.argv[1]
s = open(p).read()
entry = '''        <application name="MIO: Memories in Orbit" application_name_match="^mio\\.exe$">
            <!-- 650 MB mesh buffer read through 512 MiB + 138 MiB SSBO views: level geometry missing on A7xx -->
            <option name="tu_enable_ssbo_emulation" value="true" />
        </application>
'''
i = s.rindex('    </device>')
open(p, 'w').write(s[:i] + entry + s[i:])
PY
fi
grep -q 'application_name_match="^mio\\.exe$"' "$conf" \
	|| { echo "[common] MIO tu_enable_ssbo_emulation entry did not reach 00-turnip-defaults.conf" >&2; exit 1; }
echo "[common] MIO: tu_enable_ssbo_emulation entry present"

# UNCHARTED: Legacy of Thieves Collection ships u4.exe, tll.exe, u4-l.exe and tll-l.exe. On Adreno 750 it
# needs tu_enable_ssbo_emulation (user report 2026-11-03, same driver with the variable set by hand).
# The dot is written as [.] because the static conf generator copies the pattern into a C string.
uncharted_match='^(u4|tll)(-l)?[.]exe$'
if ! grep -qF "application_name_match=\"$uncharted_match\"" "$conf"; then
	python3 - "$conf" "$uncharted_match" <<'PY'
import sys
p, match = sys.argv[1], sys.argv[2]
s = open(p).read()
entry = f'''        <application name="UNCHARTED: Legacy of Thieves Collection" application_name_match="{match}">
            <!-- u4.exe, tll.exe, u4-l.exe, tll-l.exe: needs tu_enable_ssbo_emulation on A7xx -->
            <option name="tu_enable_ssbo_emulation" value="true" />
        </application>
'''
i = s.rindex('    </device>')
open(p, 'w').write(s[:i] + entry + s[i:])
PY
fi
grep -qF "application_name_match=\"$uncharted_match\"" "$conf" \
	|| { echo "[common] UNCHARTED tu_enable_ssbo_emulation entry did not reach 00-turnip-defaults.conf" >&2; exit 1; }
echo "[common] UNCHARTED: tu_enable_ssbo_emulation entry present"
