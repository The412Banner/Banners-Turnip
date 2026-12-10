#!/usr/bin/env python3
"""A8XX command stream storage reuse (Mesa issue 16460 idea), for listed games only.

CONTROL Resonant on the Odin 3 Portal (Adreno 830) kept faulting with
`adreno-gen8-gmu: CP BV opcode error | opcode=0x70970001` at random points (loading, menus, an
elevator), with and without DGC, LRZ or concurrent binning. Mesa issue 16460 (Hugo223, A840, D3D12
under Winlator) puts this class of CP fault on command stream storage lifecycle: the IB virtual alias
(we have it, WinNative 0005) plus reusing retired aliased storage from a bounded 256 MiB cache took
Assassin's Creed Mirage from ~16 faults per 90 s to 0. That cache was never published; this is our
own version: kgsl_bo_finish() parks an aliased BO (gem + alias, alias left bound) in a 256 MiB cache
instead of freeing it, kgsl_bo_init() takes a parked one of the same requested size and flags before
allocating. Only a full cache frees the oldest entry for real. CONTROL Resonant: 15 min, no fault.

On only with driconf tu_banners_dgc (the games in _dgc_common.GAMES, or the environment variable
tu_banners_dgc=true); other games allocate and free exactly as before. All or nothing: if Mesa moved,
the tree is left untouched (GitHub warning). Run after dgc_mr46204.py (it declares the option).
"""
import sys
from pathlib import Path

from _dgc_common import C_NAME, need_mesa, option_edits, warn, write_all

NAME = "kgsl_ib_cache.py"
need_mesa(NAME)
P = Path("src/freedreno/vulkan/tu_knl_kgsl.cc")
H = Path("src/freedreno/vulkan/tu_knl.h")
s = P.read_text()
h = H.read_text()
if "kgsl_ib_cache_get" in s:
    print(f"{NAME}: already applied")
    sys.exit(0)


def edit(old, new, what):
    global s
    if s.count(old) != 1:
        warn(NAME, f"{what}: Mesa changed ({s.count(old)} matches)")
    s = s.replace(old, new, 1)


edit('#include "util/u_vector.h"\n',
     '#include "util/u_vector.h"\n#include "util/simple_mtx.h"\n',
     "include simple_mtx")

CACHE = r'''
/* Banners-Turnip: cache of retired A8XX command stream storage (patches/dgc/kgsl_ib_cache.py,
 * Mesa issue 16460). Entries keep the gem object and its bound alias alive.
 */
struct kgsl_ib_cache_entry {
   int fd;
   uint32_t gem_handle;
   uint32_t alias_handle;
   uint64_t req_size;
   uint64_t size;
   uint64_t iova;
   uint64_t kgsl_flags;
};

#define KGSL_IB_CACHE_MAX_BYTES (256ull << 20)
#define KGSL_IB_CACHE_MAX_ENTRIES 4096

static simple_mtx_t kgsl_ib_cache_mtx = SIMPLE_MTX_INITIALIZER;
static struct kgsl_ib_cache_entry kgsl_ib_cache[KGSL_IB_CACHE_MAX_ENTRIES];
static unsigned kgsl_ib_cache_count;
static uint64_t kgsl_ib_cache_bytes;
static uint64_t kgsl_ib_cache_hits, kgsl_ib_cache_parks, kgsl_ib_cache_evicts;

static void
kgsl_ib_cache_release(const struct kgsl_ib_cache_entry *e)
{
   struct kgsl_gpumem_bind_range range = {
      .length = e->size,
      .child_id = e->gem_handle,
      .op = KGSL_GPUMEM_RANGE_OP_UNBIND,
   };
   struct kgsl_gpumem_bind_ranges unbind = {
      .ranges = (uint64_t)(uintptr_t)&range,
      .ranges_nents = 1,
      .ranges_size = sizeof(range),
      .id = e->alias_handle,
   };
   safe_ioctl(e->fd, IOCTL_KGSL_GPUMEM_BIND_RANGES, &unbind);

   struct kgsl_gpumem_free_id alias_free = { .id = e->alias_handle };
   safe_ioctl(e->fd, IOCTL_KGSL_GPUMEM_FREE_ID, &alias_free);

   struct kgsl_gpumem_free_id gem_free = { .id = e->gem_handle };
   safe_ioctl(e->fd, IOCTL_KGSL_GPUMEM_FREE_ID, &gem_free);
}

/* Takes a parked entry of the same requested size and flags, true on a hit. */
static bool
kgsl_ib_cache_get(int fd, uint64_t req_size, uint64_t kgsl_flags,
                  struct kgsl_ib_cache_entry *out)
{
   bool hit = false;
   simple_mtx_lock(&kgsl_ib_cache_mtx);
   for (unsigned i = kgsl_ib_cache_count; i-- > 0;) {
      const struct kgsl_ib_cache_entry *e = &kgsl_ib_cache[i];
      if (e->fd == fd && e->req_size == req_size && e->kgsl_flags == kgsl_flags) {
         *out = *e;
         kgsl_ib_cache_bytes -= e->size;
         kgsl_ib_cache[i] = kgsl_ib_cache[--kgsl_ib_cache_count];
         kgsl_ib_cache_hits++;
         hit = true;
         break;
      }
   }
   simple_mtx_unlock(&kgsl_ib_cache_mtx);
   return hit;
}

/* Parks an entry; frees the oldest entries for real while the cache is over its limits. */
static void
kgsl_ib_cache_put(const struct kgsl_ib_cache_entry *e)
{
   struct kgsl_ib_cache_entry evicted[8];
   unsigned n_evicted = 0;
   bool parked = false;

   simple_mtx_lock(&kgsl_ib_cache_mtx);
   while (kgsl_ib_cache_count > 0 && n_evicted < ARRAY_SIZE(evicted) &&
          (kgsl_ib_cache_count >= KGSL_IB_CACHE_MAX_ENTRIES ||
           kgsl_ib_cache_bytes + e->size > KGSL_IB_CACHE_MAX_BYTES)) {
      evicted[n_evicted++] = kgsl_ib_cache[0];
      kgsl_ib_cache_bytes -= kgsl_ib_cache[0].size;
      memmove(&kgsl_ib_cache[0], &kgsl_ib_cache[1],
              (kgsl_ib_cache_count - 1) * sizeof(kgsl_ib_cache[0]));
      kgsl_ib_cache_count--;
      kgsl_ib_cache_evicts++;
   }
   if (kgsl_ib_cache_count < KGSL_IB_CACHE_MAX_ENTRIES &&
       kgsl_ib_cache_bytes + e->size <= KGSL_IB_CACHE_MAX_BYTES) {
      kgsl_ib_cache[kgsl_ib_cache_count++] = *e;
      kgsl_ib_cache_bytes += e->size;
      kgsl_ib_cache_parks++;
      parked = true;
   }
   const uint64_t parks = kgsl_ib_cache_parks, hits = kgsl_ib_cache_hits,
                  evicts = kgsl_ib_cache_evicts, bytes = kgsl_ib_cache_bytes;
   simple_mtx_unlock(&kgsl_ib_cache_mtx);

   for (unsigned i = 0; i < n_evicted; i++)
      kgsl_ib_cache_release(&evicted[i]);
   if (!parked)
      kgsl_ib_cache_release(e);

   if ((parks & 1023) == 1)
      mesa_logi("kgsl: IB storage cache: %llu parked, %llu reused, %llu freed, %llu KiB held",
                (unsigned long long) parks, (unsigned long long) hits,
                (unsigned long long) evicts, (unsigned long long) (bytes >> 10));
}

static VkResult
kgsl_bo_init(struct tu_device *dev,
'''
edit("\nstatic VkResult\nkgsl_bo_init(struct tu_device *dev,\n", CACHE, "IB storage cache helpers")

# allocation: try the cache first for aliased command stream storage
edit("""   uint32_t id;
   uint64_t mmapsize, gpuaddr;
   int ret;

   if (kgsl_flags >> 32) {
""", """   uint32_t id;
   uint64_t mmapsize, gpuaddr;
   int ret;
   struct kgsl_ib_cache_entry cached = {};
   const bool ib_storage = dev->physical_device->instance->drirc.misc.""" + C_NAME + """ &&
                           kgsl_bo_needs_alias(dev, flags) && !lazy_vma &&
                           !(flags & TU_BO_ALLOC_REPLAYABLE);

   if (ib_storage &&
       kgsl_ib_cache_get(dev->physical_device->local_fd, size, kgsl_flags, &cached)) {
      id = cached.gem_handle;
      mmapsize = cached.size;
      gpuaddr = cached.iova;
   } else if (kgsl_flags >> 32) {
""", "cache lookup before allocation")

edit("""   } else if (kgsl_bo_needs_alias(dev, flags)) {
      result = kgsl_bo_create_alias(dev, bo, align);
      if (result != VK_SUCCESS)
         kgsl_bo_finish(dev, bo);
   }
""", """   } else if (kgsl_bo_needs_alias(dev, flags)) {
      if (cached.alias_handle) {
         bo->alias_handle = cached.alias_handle;
         bo->iova = cached.iova;
      } else {
         result = kgsl_bo_create_alias(dev, bo, align);
         if (result != VK_SUCCESS)
            kgsl_bo_finish(dev, bo);
      }
   }
   if (result == VK_SUCCESS && ib_storage && bo->alias_handle) {
      bo->ib_cache_req_size = size;
      bo->ib_cache_kgsl_flags = kgsl_flags;
   }
""", "reuse a cached alias")

# free: park aliased command stream storage instead of freeing it
edit("""   TU_RMV(bo_destroy, dev, bo);

   if (bo->alias_handle)
      kgsl_bo_destroy_alias(dev, bo);
""", """   TU_RMV(bo_destroy, dev, bo);

   if (bo->alias_handle && bo->ib_cache_req_size) {
      const struct kgsl_ib_cache_entry e = {
         .fd = dev->physical_device->local_fd,
         .gem_handle = bo->gem_handle,
         .alias_handle = bo->alias_handle,
         .req_size = bo->ib_cache_req_size,
         .size = bo->size,
         .iova = bo->iova,
         .kgsl_flags = bo->ib_cache_kgsl_flags,
      };
      /* Tell sparse array that entry is free; the KGSL objects live on in the cache. */
      memset(bo, 0, sizeof(*bo));
      kgsl_ib_cache_put(&e);
      return;
   }

   if (bo->alias_handle)
      kgsl_bo_destroy_alias(dev, bo);
""", "park instead of free")
old = "   uint32_t alias_handle;\n"
if h.count(old) != 1:
    warn(NAME, f"tu_knl.h: alias_handle field not found ({h.count(old)})")
h = h.replace(old, old + "   uint64_t ib_cache_req_size;  /* Banners-Turnip IB storage cache */\n"
                         "   uint64_t ib_cache_kgsl_flags;\n", 1)
opts = option_edits()
if opts is None:
    warn(NAME, "driconf files changed upstream (option anchor not found)")
write_all(opts + [(P, s), (H, h)])
print(f"{NAME}: A8XX command stream storage reuse added, on only with driconf tu_banners_dgc")
