#!/usr/bin/env python3
"""TEST BUILD ONLY: log big KGSL BOs (name, size, running total) and whether the IB storage cache runs.

Env TU_BO_LOG_MB=<n>: every BO of n MB or more is printed to stderr as
"TU_BO: +<KB> KB '<name>' flags 0x.. total <MB> MB" (and on free "TU_BO: -..."), plus a summary
line every +512 MB. Once per process: "TU_BO: banners_dgc=.. has_sparse=.. chip=..". The IB storage
cache summary line also goes to stderr. Run after kgsl_ib_cache.py.
"""
import sys
from pathlib import Path

NAME = "diag_bo_log.py"
P = Path("src/freedreno/vulkan/tu_knl_kgsl.cc")
s = P.read_text()

def edit(old, new, what):
    global s
    if s.count(old) != 1:
        sys.exit(f"{NAME}: {what}: {s.count(old)} matches")
    s = s.replace(old, new, 1)

edit("\nstatic VkResult\nkgsl_bo_init(struct tu_device *dev,\n",
     "\nstatic uint64_t tu_diag_bo_total, tu_diag_bo_next;\nstatic int tu_diag_bo_lim = -2;\n"
     "static int tu_diag_bo_limit(void)\n{\n   if (tu_diag_bo_lim == -2) {\n      const char *e = getenv(\"TU_BO_LOG_MB\");\n"
     "      tu_diag_bo_lim = e ? atoi(e) : -1;\n   }\n   return tu_diag_bo_lim;\n}\n"
     "\nstatic VkResult\nkgsl_bo_init(struct tu_device *dev,\n", "helpers")

edit("""   *out_bo = bo;

   TU_RMV(bo_allocate, dev, bo);""", """   *out_bo = bo;

   if (tu_diag_bo_limit() >= 0) {
      static bool said;
      if (!said) {
         said = true;
         fprintf(stderr, "TU_BO: banners_dgc=%d has_sparse=%d chip=%d\\n",
                 (int) dev->physical_device->instance->drirc.misc.banners_dgc,
                 (int) dev->physical_device->has_sparse, (int) dev->physical_device->info->chip);
      }
      const uint64_t t = __atomic_add_fetch(&tu_diag_bo_total, mmapsize, __ATOMIC_RELAXED);
      if (mmapsize >= ((uint64_t) tu_diag_bo_limit() << 20))
         fprintf(stderr, "TU_BO: +%llu KB '%s' flags 0x%llx alias %d lazy %d total %llu MB\\n",
                 (unsigned long long) (mmapsize >> 10), name ? name : "?", (unsigned long long) flags,
                 (int) (bo->alias_handle != 0), (int) (lazy_vma != NULL), (unsigned long long) (t >> 20));
      if (t >= tu_diag_bo_next) {
         tu_diag_bo_next = t + (512ull << 20);
         fprintf(stderr, "TU_BO: total %llu MB\\n", (unsigned long long) (t >> 20));
      }
   }

   TU_RMV(bo_allocate, dev, bo);""", "log on alloc")

edit("""   tu_debug_bos_del(dev, bo);
   tu_dump_bo_del(dev, bo);
""", """   tu_debug_bos_del(dev, bo);
   tu_dump_bo_del(dev, bo);
   if (tu_diag_bo_limit() >= 0) {
      const uint64_t t = __atomic_sub_fetch(&tu_diag_bo_total, bo->size, __ATOMIC_RELAXED);
      if (bo->size >= ((uint64_t) tu_diag_bo_limit() << 20))
         fprintf(stderr, "TU_BO: -%llu KB total %llu MB\\n", (unsigned long long) (bo->size >> 10),
                 (unsigned long long) (t >> 20));
   }
""", "log on free")

old = 'mesa_logi("kgsl: IB storage cache: %llu parked, %llu reused, %llu freed, %llu KiB held",'
edit(old, 'fprintf(stderr, "kgsl: IB storage cache: %llu parked, %llu reused, %llu freed, %llu KiB held\\n",', "cache line to stderr")
if "#include <stdio.h>" not in s:
    edit("#include <sys/mman.h>\n", "#include <sys/mman.h>\n#include <stdio.h>\n", "stdio")
P.write_text(s)
print(f"{NAME}: TU_BO_LOG_MB diagnostics added (test build)")
