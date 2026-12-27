#!/usr/bin/env python3
"""TEST BUILD ONLY: small GPU buffers are never given back while the program runs.

DEATHLOOP and CONTROL Resonant (vkd3d-proton) on an Adreno 830 end in "CP ... opcode error" or a hang
a few seconds after loading, with Banners-AIO and with DD-Turnip. Mesa issue 16460 suspects that
command stream memory goes back while the GPU still reads it. This proves it or rules it out: every
buffer of at most TU_KEEP_FREED_KB (default 2048, 0 = off) stays allocated and bound on the GPU, only
its CPU mapping goes. Memory is lost on purpose. One line for each 1000 kept buffers on stderr.
"""
import sys
from pathlib import Path

P = Path("src/freedreno/vulkan/tu_knl_kgsl.cc")
s = P.read_text()
old = """   tu_debug_bos_del(dev, bo);
   tu_dump_bo_del(dev, bo);
"""
if s.count(old) != 1:
    sys.exit(f"keep_freed.py: {s.count(old)} matches")
s = s.replace(old, old + """
   static int keep_kb = -1;
   if (keep_kb < 0) {
      const char *e = getenv("TU_KEEP_FREED_KB");
      keep_kb = e ? atoi(e) : 2048;
      fprintf(stderr, "TU_KEEP: buffers up to %d KB are not given back\\n", keep_kb);
   }
   if (keep_kb && bo->shared_fd == -1 && bo->size <= (uint64_t) keep_kb * 1024) {
      static uint64_t kept, bytes;
      const uint64_t n = __atomic_add_fetch(&kept, 1, __ATOMIC_RELAXED);
      const uint64_t b = __atomic_add_fetch(&bytes, bo->size, __ATOMIC_RELAXED);
      if (n % 1000 == 0)
         fprintf(stderr, "TU_KEEP: %llu buffers, %llu MB\\n", (unsigned long long) n,
                 (unsigned long long) (b >> 20));
      if (bo->map)
         munmap(bo->map, bo->size);
      memset(bo, 0, sizeof(*bo));
      return;
   }
""")
if "#include <stdio.h>" not in s:
    s = s.replace("#include <sys/mman.h>\n", "#include <sys/mman.h>\n#include <stdio.h>\n", 1)
assert "#include <stdio.h>" in s
P.write_text(s)
print("keep_freed.py: small buffers are kept (test build)")
