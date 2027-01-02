#!/usr/bin/env python3
"""A8xx on KGSL: the driver's own small GPU buffers are used again instead of being given back.

DirectX 12 games (DEATHLOOP, CONTROL Resonant) stopped on an Adreno 830 with "CP ... opcode error"
or a hang, minutes into the game, with Banners-AIO, with DD-Turnip and in Wine without HDR. The
command processor then finds zeros or old data where commands belong. DEATHLOOP: 6 of 6 runs dead
within 5 minutes; with a test build that never gave buffers of up to 2 MB back, 16 minutes without
one fault. Same class as Mesa issue 16460 (A840), whose author saw the faults go once retired command
stream memory was used again. Fetching command streams through an alias (a8xx-winnative/0005) is not
enough: the state a draw points to lies in other buffers of the driver.

So buffers the driver makes for itself (command streams, pipeline state, query pools, status), up to
2 MB, wait here with their GPU address and CPU mapping when they are finished and serve the next
request of about their size, oldest first. DEATHLOOP makes and drops about 400 of them a second, so
this also saves that many round trips to the kernel. The memory of the application is not touched.
What waits is limited to 1/32 of the RAM (128 to 512 MB); above that the oldest really goes.

The tu_bo of a kept buffer is cleared while the list is locked. Until 2027-01-02 that came after
the lock: another thread could already have the buffer again, lost its address, and recorded a jump
to address 0 (GTA V Enhanced on an Adreno 850, "CP opcode error, opcode 0", twice in the same scene).

TU_BO_REUSE=0 switches it off. TU_BO_REUSE_LOG=1 writes what it does to stderr.
All or nothing: if Mesa moved, the tree is left as it was (GitHub warning). Run after 0005.
"""
import sys
from pathlib import Path

NAME = "kgsl_bo_reuse.py"
C = Path("src/freedreno/vulkan/tu_knl_kgsl.cc")
H = Path("src/freedreno/vulkan/tu_knl.h")
c, h = C.read_text(), H.read_text()
if "kgsl_reuse_take" in c:
    print(f"{NAME}: already applied, nothing to do")
    sys.exit(0)


def edit(text, old, new, what):
    if text.count(old) != 1:
        print(f"::warning::{NAME}: {what}: Mesa changed ({text.count(old)} matches), left out, nothing to do")
        sys.exit(0)
    return text.replace(old, new, 1)


h = edit(h, """   /* Virtual BO the GPU accesses this BO through, or 0 if none. */
   uint32_t alias_handle;
""", """   /* Virtual BO the GPU accesses this BO through, or 0 if none. */
   uint32_t alias_handle;

   /* Used again instead of being freed (kgsl_reuse_put), with these flags. */
   bool reusable;
   uint64_t reuse_flags;
""", "tu_bo")

c = edit(c, '#include "util/u_vector.h"\n',
         '#include "util/u_vector.h"\n#include "util/os_misc.h"\n#include "util/simple_mtx.h"\n', "includes")
if "#include <stdio.h>" not in c:
    c = edit(c, "#include <sys/mman.h>\n", "#include <sys/mman.h>\n#include <stdio.h>\n", "stdio")

HELPERS = r'''
/* On A8XX the CP now and then reads zeros or old data from live command
 * streams and draw state once buffers of the driver are freed at a high rate
 * (Mesa issue 16460). The driver's own small buffers are therefore kept, with
 * their GPU address and CPU mapping, and used again.
 */
#define KGSL_REUSE_MAX_BO_SIZE (2ull << 20)
#define KGSL_REUSE_PAGES       (KGSL_REUSE_MAX_BO_SIZE >> 12)
#define KGSL_REUSE_ENTRIES     8192
#define KGSL_REUSE_MAPS        4096

struct kgsl_reuse_entry {
   uint64_t size, iova, flags;
   void *map;
   uint32_t gem_handle, alias_handle;
   int fd;
   /* Neighbours of the same size and of the same age, -1 = none. */
   int size_prev, size_next, age_prev, age_next;
};

struct kgsl_reuse_list {
   int first, last;
};

static struct {
   simple_mtx_t mtx;
   bool ready, off, log;
   uint64_t max_bytes, bytes;
   uint32_t count, maps;
   uint64_t kept, reused, freed;
   int unused;
   struct kgsl_reuse_list age;
   struct kgsl_reuse_list sizes[KGSL_REUSE_PAGES + 1];
   struct kgsl_reuse_entry entries[KGSL_REUSE_ENTRIES];
} kgsl_reuse = { SIMPLE_MTX_INITIALIZER };

/* With the lock held. */
static void
kgsl_reuse_prepare(void)
{
   if (kgsl_reuse.ready)
      return;

   kgsl_reuse.off = !debug_get_bool_option("TU_BO_REUSE", true);
   kgsl_reuse.log = debug_get_bool_option("TU_BO_REUSE_LOG", false);

   uint64_t ram = 0;
   os_get_total_physical_memory(&ram);
   kgsl_reuse.max_bytes = CLAMP(ram / 32, 128ull << 20, 512ull << 20);

   kgsl_reuse.age = { -1, -1 };
   for (unsigned i = 0; i <= KGSL_REUSE_PAGES; i++)
      kgsl_reuse.sizes[i] = { -1, -1 };
   for (int i = 0; i < KGSL_REUSE_ENTRIES; i++)
      kgsl_reuse.entries[i].age_next = i + 1 < KGSL_REUSE_ENTRIES ? i + 1 : -1;
   kgsl_reuse.unused = 0;
   kgsl_reuse.ready = true;
}

/* Takes entry i out of the lists. With the lock held. */
static struct kgsl_reuse_entry
kgsl_reuse_unlink(int i)
{
   struct kgsl_reuse_entry *all = kgsl_reuse.entries, *e = &all[i];
   struct kgsl_reuse_list *size = &kgsl_reuse.sizes[e->size >> 12];
   struct kgsl_reuse_list *age = &kgsl_reuse.age;

   *(e->size_prev >= 0 ? &all[e->size_prev].size_next : &size->first) = e->size_next;
   *(e->size_next >= 0 ? &all[e->size_next].size_prev : &size->last) = e->size_prev;
   *(e->age_prev >= 0 ? &all[e->age_prev].age_next : &age->first) = e->age_next;
   *(e->age_next >= 0 ? &all[e->age_next].age_prev : &age->last) = e->age_prev;

   kgsl_reuse.bytes -= e->size;
   kgsl_reuse.count--;
   if (e->map)
      kgsl_reuse.maps--;

   const struct kgsl_reuse_entry out = *e;
   e->age_next = kgsl_reuse.unused;
   kgsl_reuse.unused = i;
   return out;
}

/* Gives the memory back to the kernel. Without the lock. */
static void
kgsl_reuse_release(const struct kgsl_reuse_entry *e)
{
   if (e->map)
      munmap(e->map, e->size);

   if (e->alias_handle) {
      struct kgsl_gpumem_bind_range range = {
         .length = e->size,
         .child_id = e->gem_handle,
         .op = KGSL_GPUMEM_RANGE_OP_UNBIND,
      };
      struct kgsl_gpumem_bind_ranges unbind = {
         .ranges = (uint64_t) (uintptr_t) &range,
         .ranges_nents = 1,
         .ranges_size = sizeof(range),
         .id = e->alias_handle,
      };
      safe_ioctl(e->fd, IOCTL_KGSL_GPUMEM_BIND_RANGES, &unbind);

      struct kgsl_gpumem_free_id alias = { .id = e->alias_handle };
      safe_ioctl(e->fd, IOCTL_KGSL_GPUMEM_FREE_ID, &alias);
   }

   struct kgsl_gpumem_free_id gem = { .id = e->gem_handle };
   safe_ioctl(e->fd, IOCTL_KGSL_GPUMEM_FREE_ID, &gem);
}

/* A kept buffer with these flags of size bytes up to a quarter more. */
static bool
kgsl_reuse_take(int fd, uint64_t size, uint64_t flags, struct kgsl_reuse_entry *out)
{
   const uint64_t pages = DIV_ROUND_UP(size, 4096);
   const uint64_t most = MIN2(pages + pages / 4, KGSL_REUSE_PAGES);
   bool found = false;

   simple_mtx_lock(&kgsl_reuse.mtx);
   kgsl_reuse_prepare();
   for (uint64_t p = pages; p <= most && !found && kgsl_reuse.count; p++) {
      for (int i = kgsl_reuse.sizes[p].first; i >= 0; i = kgsl_reuse.entries[i].size_next) {
         if (kgsl_reuse.entries[i].fd == fd && kgsl_reuse.entries[i].flags == flags) {
            *out = kgsl_reuse_unlink(i);
            kgsl_reuse.reused++;
            found = true;
            break;
         }
      }
   }
   simple_mtx_unlock(&kgsl_reuse.mtx);
   return found;
}

/* Keeps a finished buffer and clears its tu_bo. False: it has to be freed as usual. */
static bool
kgsl_reuse_put(struct tu_device *dev, int fd, struct tu_bo *bo)
{
   if (!bo->reusable || bo->shared_fd != -1 || bo->never_unmap ||
       bo->size > KGSL_REUSE_MAX_BO_SIZE)
      return false;

   struct kgsl_reuse_entry gone[8];
   unsigned n_gone = 0;
   bool keep = false, unmap = false;
   void *const map = bo->map;
   const uint64_t map_size = bo->size;

   simple_mtx_lock(&kgsl_reuse.mtx);
   kgsl_reuse_prepare();
   if (!kgsl_reuse.off) {
      while (kgsl_reuse.count && n_gone < ARRAY_SIZE(gone) &&
             (kgsl_reuse.unused < 0 || kgsl_reuse.bytes + bo->size > kgsl_reuse.max_bytes))
         gone[n_gone++] = kgsl_reuse_unlink(kgsl_reuse.age.first);
      kgsl_reuse.freed += n_gone;

      if (kgsl_reuse.unused >= 0) {
         struct kgsl_reuse_entry *all = kgsl_reuse.entries;
         struct kgsl_reuse_list *size = &kgsl_reuse.sizes[bo->size >> 12];
         struct kgsl_reuse_list *age = &kgsl_reuse.age;
         const int i = kgsl_reuse.unused;

         kgsl_reuse.unused = all[i].age_next;
         /* A process may only have so many mappings. */
         unmap = bo->map && kgsl_reuse.maps >= KGSL_REUSE_MAPS;
         all[i] = {
            .size = bo->size,
            .iova = bo->iova,
            .flags = bo->reuse_flags,
            .map = unmap ? NULL : bo->map,
            .gem_handle = bo->gem_handle,
            .alias_handle = bo->alias_handle,
            .fd = fd,
            .size_prev = size->last,
            .size_next = -1,
            .age_prev = age->last,
            .age_next = -1,
         };
         *(size->last >= 0 ? &all[size->last].size_next : &size->first) = i;
         size->last = i;
         *(age->last >= 0 ? &all[age->last].age_next : &age->first) = i;
         age->last = i;

         kgsl_reuse.bytes += bo->size;
         kgsl_reuse.count++;
         if (all[i].map)
            kgsl_reuse.maps++;
         keep = true;

         if (kgsl_reuse.log && kgsl_reuse.kept++ % 20000 == 0)
            fprintf(stderr, "TU_BO_REUSE: %llu kept, %llu used again, %llu freed; %u wait, %llu of %llu MB\n",
                    (unsigned long long) kgsl_reuse.kept, (unsigned long long) kgsl_reuse.reused,
                    (unsigned long long) kgsl_reuse.freed, kgsl_reuse.count,
                    (unsigned long long) (kgsl_reuse.bytes >> 20),
                    (unsigned long long) (kgsl_reuse.max_bytes >> 20));

         /* The next owner has the same handle and so the same tu_bo, and may
          * take it as soon as the lock is gone: clear it before that.
          */
         TU_RMV(bo_destroy, dev, bo);
         memset(bo, 0, sizeof(*bo));
      }
   }
   simple_mtx_unlock(&kgsl_reuse.mtx);

   if (unmap)
      munmap(map, map_size);
   for (unsigned i = 0; i < n_gone; i++)
      kgsl_reuse_release(&gone[i]);
   return keep;
}

/* The file of the device is about to be closed. */
static void
kgsl_reuse_forget(int fd)
{
   simple_mtx_lock(&kgsl_reuse.mtx);
   kgsl_reuse_prepare();
   int i = kgsl_reuse.age.first;
   while (i >= 0) {
      const int next = kgsl_reuse.entries[i].age_next;
      if (kgsl_reuse.entries[i].fd == fd) {
         const struct kgsl_reuse_entry e = kgsl_reuse_unlink(i);
         kgsl_reuse_release(&e);
      }
      i = next;
   }
   simple_mtx_unlock(&kgsl_reuse.mtx);
}

static VkResult
kgsl_bo_init(struct tu_device *dev,
'''
c = edit(c, "\nstatic VkResult\nkgsl_bo_init(struct tu_device *dev,\n", HELPERS, "helpers")

c = edit(c, """   uint32_t id;
   uint64_t mmapsize, gpuaddr;
   int ret;

   if (kgsl_flags >> 32) {
""", """   uint32_t id;
   uint64_t mmapsize, gpuaddr;
   int ret;

   /* Not the application's memory, and nothing the CPU caches on its own. */
   const bool reusable =
      dev->physical_device->info->chip >= A8XX && size <= KGSL_REUSE_MAX_BO_SIZE &&
      !lazy_vma && !client_iova && !(flags & TU_BO_ALLOC_REPLAYABLE) &&
      !(base && base->type == VK_OBJECT_TYPE_DEVICE_MEMORY) &&
      (!(mem_property & VK_MEMORY_PROPERTY_HOST_CACHED_BIT) ||
       (mem_property & VK_MEMORY_PROPERTY_HOST_COHERENT_BIT));
   struct kgsl_reuse_entry kept = {};

   if (reusable && kgsl_reuse_take(dev->physical_device->local_fd, size, kgsl_flags, &kept)) {
      id = kept.gem_handle;
      mmapsize = kept.size;
      gpuaddr = kept.iova;
   } else if (kgsl_flags >> 32) {
""", "allocation")

c = edit(c, """      .shared_fd = -1,
      .base = base,
   };

   tu_dump_bo_init(dev, bo);

   VkResult result = VK_SUCCESS;
""", """      .shared_fd = -1,
      .base = base,
   };
   bo->map = kept.map;
   bo->alias_handle = kept.alias_handle;
   bo->reusable = reusable;
   bo->reuse_flags = kgsl_flags;

   tu_dump_bo_init(dev, bo);

   VkResult result = VK_SUCCESS;

   /* New memory from the kernel is zeroed, and not only command streams, which
    * are always written first, may count on it.
    */
   if (kept.gem_handle && !(flags & TU_BO_ALLOC_NO_32B_ROLLOVER)) {
      if (!bo->map)
         result = kgsl_bo_map(dev, bo, NULL);
      if (result != VK_SUCCESS) {
         bo->reusable = false;
         kgsl_bo_finish(dev, bo);
         return result;
      }
      memset(bo->map, 0, bo->size);
   }
""", "new tu_bo")

c = edit(c, "   } else if (kgsl_bo_needs_alias(dev, flags)) {\n",
         "   } else if (kgsl_bo_needs_alias(dev, flags) && !kept.alias_handle) {\n", "alias")

c = edit(c, """   tu_debug_bos_del(dev, bo);
   tu_dump_bo_del(dev, bo);
""", """   tu_debug_bos_del(dev, bo);
   tu_dump_bo_del(dev, bo);

   if (kgsl_reuse_put(dev, dev->physical_device->local_fd, bo))
      return;
""", "free")

c = edit(c, """kgsl_device_finish(struct tu_device *dev)
{
   /* No-op */
}
""", """kgsl_device_finish(struct tu_device *dev)
{
   kgsl_reuse_forget(dev->physical_device->local_fd);
}
""", "device end")

if "\nkgsl_bo_map(struct tu_device *dev" in c and "static VkResult\nkgsl_bo_map(struct tu_device *dev, struct tu_bo *bo, void *placed_addr);" not in c:
    c = edit(c, "static void kgsl_bo_finish(struct tu_device *dev, struct tu_bo *bo);\n",
             "static void kgsl_bo_finish(struct tu_device *dev, struct tu_bo *bo);\n"
             "static VkResult kgsl_bo_map(struct tu_device *dev, struct tu_bo *bo, void *placed_addr);\n", "declaration")

C.write_text(c)
H.write_text(h)
print(f"{NAME}: the driver's own small buffers are used again on A8xx")
