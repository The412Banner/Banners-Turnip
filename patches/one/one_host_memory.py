#!/usr/bin/env python3
"""
VK_EXT_external_memory_host on KGSL, opt-in with TU_HOST_MEMORY=1 (default off: the extension is not
listed and nothing changes).

Why: vkd3d-proton maps ID3D12Device3::OpenExistingHeapFromAddress(1) / OpenExistingHeapFromFileMapping
to VK_EXT_external_memory_host (libs/vkd3d/device.c d3d12_device_OpenExistingHeapFromAddress1); without
the extension it makes an ordinary heap and the GPU never sees the application's bytes. The Xbox runtime
"victory" (VICTORY_INPLACE) uses that call to let shaders read title memory where it is instead of
keeping copies in GPU memory; on a phone those copies are what Android kills the game for.

How: KGSL can map ordinary process memory into the GPU: IOCTL_KGSL_GPUOBJ_IMPORT with
KGSL_USER_MEM_TYPE_ADDR (the kernel pins the pages; priv_len carries the LENGTH of the range, not the
size of the struct). Checked on an Adreno 750 (AYANEO Pocket FIT, 2026-11-29): private anonymous
memory, memfd shared views, the same range twice: all import; PROT_NONE reservations are refused.
Only listed where KGSL has I/O-coherent write-back memory (has_cached_coherent_memory), because the
CPU side of imported memory is cached and the GPU must snoop it.

Read-only (write-watched) pages: KGSL pins for writing and refuses them (EFAULT); their parts are
made writable for the pin and get their protection back right after (checked on the FIT: the import
holds after the pages go read-only again). PROT_NONE (guard) parts too, since a failed import makes
vkd3d-proton fall back to a separate heap silently; only gaps (unmapped) fail.

Also TU_CACHE_BUILD_ID=<hex>: the shader/pipeline cache key uses these build-id bytes instead of this
library's (a test build with an unchanged compiler keeps another build's warm caches; a cold cache made
GTA6/victory crash in vkCreateComputePipelines on every first run of a new build).

Changes: tu_bo.host_ptr + tu_knl.bo_init_userptr (KGSL only), tu_bo_init_userptr, kgsl_bo_init_userptr,
kgsl_bo_finish leaves a host pointer mapped, vkAllocateMemory takes VkImportMemoryHostPointerInfoEXT,
vkGetMemoryHostPointerPropertiesEXT, minImportedHostPointerAlignment = page size.

Generated-by: LLM
"""
import sys
from pathlib import Path

VK = Path("src/freedreno/vulkan")


def die(msg):
    sys.exit(f"one_host_memory.py: {msg}")


def edit(rel, anchor, new, marker):
    p = VK / rel
    s = p.read_text()
    if marker in s:
        print(f"  {rel}: {marker!r} already there")
        return
    n = s.count(anchor)
    if n != 1:
        die(f"{rel}: anchor found {n} times: {anchor[:70]!r}")
    p.write_text(s.replace(anchor, new, 1))
    print(f"  {rel}: patched ({marker})")


# --- tu_knl.h -----------------------------------------------------------------------------------
edit("tu_knl.h",
     "   bool lazy : 1;\n",
     "   bool lazy : 1;\n"
     "   /* Imported application memory (VK_EXT_external_memory_host): map is the\n"
     "    * application's pointer and is never unmapped by us.\n"
     "    */\n"
     "   bool host_ptr : 1;\n",
     "bool host_ptr : 1;")

edit("tu_knl.h",
     "   int (*bo_export_dmabuf)(struct tu_device *dev, struct tu_bo *bo);\n",
     "   /* Optional (KGSL): import application memory. */\n"
     "   VkResult (*bo_init_userptr)(struct tu_device *dev, struct tu_bo **out_bo,\n"
     "                               void *host_ptr, uint64_t size,\n"
     "                               enum tu_bo_alloc_flags flags);\n"
     "   int (*bo_export_dmabuf)(struct tu_device *dev, struct tu_bo *bo);\n",
     "(*bo_init_userptr)")

edit("tu_knl.h",
     "int\ntu_bo_export_dmabuf(struct tu_device *dev, struct tu_bo *bo);\n",
     "VkResult\n"
     "tu_bo_init_userptr(struct tu_device *dev,\n"
     "                   struct tu_bo **bo,\n"
     "                   void *host_ptr,\n"
     "                   uint64_t size,\n"
     "                   enum tu_bo_alloc_flags flags);\n"
     "\n"
     "bool\n"
     "tu_physical_device_has_host_memory(const struct tu_physical_device *device);\n"
     "\n"
     "int\ntu_bo_export_dmabuf(struct tu_device *dev, struct tu_bo *bo);\n",
     "tu_bo_init_userptr(struct tu_device *dev,")

# --- tu_knl.cc ----------------------------------------------------------------------------------
edit("tu_knl.cc",
     "int\ntu_bo_export_dmabuf(struct tu_device *dev, struct tu_bo *bo)\n{",
     "bool\n"
     "tu_physical_device_has_host_memory(const struct tu_physical_device *device)\n"
     "{\n"
     "   static int enabled = -1;\n"
     "   if (enabled < 0)\n"
     "      enabled = debug_get_bool_option(\"TU_HOST_MEMORY\", false);\n"
     "   return enabled && device->instance->knl->bo_init_userptr &&\n"
     "          device->has_cached_coherent_memory;\n"
     "}\n"
     "\n"
     "VkResult\n"
     "tu_bo_init_userptr(struct tu_device *dev,\n"
     "                   struct tu_bo **bo,\n"
     "                   void *host_ptr,\n"
     "                   uint64_t size,\n"
     "                   enum tu_bo_alloc_flags flags)\n"
     "{\n"
     "   if (!tu_physical_device_has_host_memory(dev->physical_device))\n"
     "      return vk_error(dev, VK_ERROR_INVALID_EXTERNAL_HANDLE);\n"
     "   if (((uintptr_t) host_ptr | size) & (os_page_size - 1))\n"
     "      return vk_errorf(dev, VK_ERROR_INVALID_EXTERNAL_HANDLE,\n"
     "                       \"host pointer %p + %\" PRIu64 \" not page aligned\",\n"
     "                       host_ptr, size);\n"
     "   VkResult result =\n"
     "      dev->instance->knl->bo_init_userptr(dev, bo, host_ptr, size, flags);\n"
     "   if (result != VK_SUCCESS)\n"
     "      return result;\n"
     "   if (!(*bo)->unique_id)\n"
     "      (*bo)->unique_id = (*bo)->gem_handle;\n"
     "   return VK_SUCCESS;\n"
     "}\n"
     "\n"
     "int\ntu_bo_export_dmabuf(struct tu_device *dev, struct tu_bo *bo)\n{",
     "tu_physical_device_has_host_memory(const struct tu_physical_device *device)\n{")

# --- tu_knl_kgsl.cc -----------------------------------------------------------------------------
edit("tu_knl_kgsl.cc",
     "static int\nkgsl_bo_export_dmabuf(struct tu_device *dev, struct tu_bo *bo)\n",
     "/* Write-watched application pages are mapped read-only (Wine's\n"
     " * MEM_WRITE_WATCH, runtimes that watch for CPU writes). KGSL pins user\n"
     " * memory for writing and refuses read-only pages (EFAULT). The read-only\n"
     " * parts are made writable for the pin and get their protection back right\n"
     " * after: the pinned pages stay the GPU's whatever the CPU protection is.\n"
     " * No-access parts (guard pages) are included: vkd3d-proton falls back to a\n"
     " * separate heap when an import fails, which would silently break aliasing.\n"
     " * Callers import committed memory (victory checks VirtualQuery first).\n"
     " */\n"
     "static int\n"
     "kgsl_import_useraddr_ro(int fd, struct kgsl_gpuobj_import *req,\n"
     "                        uintptr_t start, uint64_t size)\n"
     "{\n"
     "   struct ro_part { uintptr_t from, to; int prot; } parts[256];\n"
     "   unsigned n = 0;\n"
     "   uintptr_t end = start + size, covered = start;\n"
     "   bool ok = true;\n"
     "   char line[512];\n"
     "   FILE *f = fopen(\"/proc/self/maps\", \"re\");\n"
     "   if (!f) {\n"
     "      errno = EFAULT;\n"
     "      return -1;\n"
     "   }\n"
     "   while (fgets(line, sizeof(line), f)) {\n"
     "      unsigned long lo, hi;\n"
     "      char perms[5] = { 0 };\n"
     "      if (sscanf(line, \"%lx-%lx %4s\", &lo, &hi, perms) != 3 || hi <= start)\n"
     "         continue;\n"
     "      if (lo >= end)\n"
     "         break;\n"
     "      if (lo > covered || n == ARRAY_SIZE(parts)) {\n"
     "         ok = false;\n"
     "         break;\n"
     "      }\n"
     "      uintptr_t from = MAX2((uintptr_t) lo, start), to = MIN2((uintptr_t) hi, end);\n"
     "      if (perms[1] != 'w')\n"
     "         parts[n++] = (struct ro_part) { from, to, (perms[0] == 'r' ? PROT_READ : 0) | (perms[2] == 'x' ? PROT_EXEC : 0) };\n"
     "      covered = to;\n"
     "   }\n"
     "   fclose(f);\n"
     "   if (!ok || covered < end || n == 0) {\n"
     "      errno = EFAULT;\n"
     "      return -1;\n"
     "   }\n"
     "   for (unsigned i = 0; i < n; i++)\n"
     "      mprotect((void *) parts[i].from, parts[i].to - parts[i].from,\n"
     "               parts[i].prot | PROT_WRITE);\n"
     "   int ret = safe_ioctl(fd, IOCTL_KGSL_GPUOBJ_IMPORT, req);\n"
     "   int saved = errno;\n"
     "   for (unsigned i = 0; i < n; i++)\n"
     "      mprotect((void *) parts[i].from, parts[i].to - parts[i].from,\n"
     "               parts[i].prot);\n"
     "   static int said;\n"
     "   if (said < 8) {\n"
     "      said++;\n"
     "      fprintf(stderr, \"TU_HOST_MEMORY: import of %p + %\" PRIu64 \" with %u read-only part(s) made writable for the pin: %s\\n\",\n"
     "              (void *) start, size, n, ret ? strerror(saved) : \"ok\");\n"
     "   }\n"
     "   errno = saved;\n"
     "   return ret;\n"
     "}\n"
     "\n"
     "static VkResult\n"
     "kgsl_bo_init_userptr(struct tu_device *dev,\n"
     "                     struct tu_bo **out_bo,\n"
     "                     void *host_ptr,\n"
     "                     uint64_t size,\n"
     "                     enum tu_bo_alloc_flags flags)\n"
     "{\n"
     "   struct kgsl_gpuobj_import_useraddr import_addr = {\n"
     "      .virtaddr = (uint64_t) (uintptr_t) host_ptr,\n"
     "   };\n"
     "   /* For KGSL_USER_MEM_TYPE_ADDR the kernel takes the length of the range\n"
     "    * from priv_len (kgsl _gpuobj_map_useraddr), not the size of the struct.\n"
     "    */\n"
     "   struct kgsl_gpuobj_import req = {\n"
     "      .priv = reinterpret_cast<uintptr_t>(&import_addr),\n"
     "      .priv_len = size,\n"
     "      .flags = KGSL_MEMFLAGS_IOCOHERENT |\n"
     "               ((uint64_t) KGSL_CACHEMODE_WRITEBACK << KGSL_CACHEMODE_SHIFT),\n"
     "      .type = KGSL_USER_MEM_TYPE_ADDR,\n"
     "   };\n"
     "   if (flags & TU_BO_ALLOC_GPU_READ_ONLY)\n"
     "      req.flags |= KGSL_MEMFLAGS_GPUREADONLY;\n"
     "\n"
     "   int ret = safe_ioctl(dev->physical_device->local_fd,\n"
     "                        IOCTL_KGSL_GPUOBJ_IMPORT, &req);\n"
     "   if (ret && (errno == EFAULT || errno == EINVAL) &&\n"
     "       !(flags & TU_BO_ALLOC_GPU_READ_ONLY))\n"
     "      ret = kgsl_import_useraddr_ro(dev->physical_device->local_fd, &req,\n"
     "                                    (uintptr_t) host_ptr, size);\n"
     "   if (ret) {\n"
     "      int err = errno;\n"
     "      static int failed;\n"
     "      if (failed < 16) {\n"
     "         failed++;\n"
     "         fprintf(stderr, \"TU_HOST_MEMORY: import of %p + %\" PRIu64 \" FAILED: %s; mappings:\\n\",\n"
     "                 host_ptr, size, strerror(err));\n"
     "         FILE *mf = fopen(\"/proc/self/maps\", \"re\");\n"
     "         char ln[512];\n"
     "         uintptr_t lo0 = (uintptr_t) host_ptr, hi0 = lo0 + size;\n"
     "         while (mf && fgets(ln, sizeof(ln), mf)) {\n"
     "            unsigned long lo, hi;\n"
     "            if (sscanf(ln, \"%lx-%lx\", &lo, &hi) == 2 && hi > lo0 && lo < hi0)\n"
     "               fprintf(stderr, \"TU_HOST_MEMORY:   %s\", ln);\n"
     "         }\n"
     "         if (mf)\n"
     "            fclose(mf);\n"
     "      }\n"
     "      return vk_errorf(dev, VK_ERROR_INVALID_EXTERNAL_HANDLE,\n"
     "                       \"Failed to import host memory %p + %\" PRIu64 \" (%s)\",\n"
     "                       host_ptr, size, strerror(err));\n"
     "   }\n"
     "\n"
     "   struct kgsl_gpuobj_info info_req = {\n"
     "      .id = req.id,\n"
     "   };\n"
     "   ret = safe_ioctl(dev->physical_device->local_fd,\n"
     "                    IOCTL_KGSL_GPUOBJ_INFO, &info_req);\n"
     "   if (ret) {\n"
     "      struct kgsl_gpumem_free_id free_req = {\n"
     "         .id = req.id,\n"
     "      };\n"
     "      safe_ioctl(dev->physical_device->local_fd, IOCTL_KGSL_GPUMEM_FREE_ID,\n"
     "                 &free_req);\n"
     "      return vk_errorf(dev, VK_ERROR_INVALID_EXTERNAL_HANDLE,\n"
     "                       \"Failed to get host memory info (%s)\", strerror(errno));\n"
     "   }\n"
     "\n"
     "   struct tu_bo *bo = tu_device_lookup_bo(dev, req.id);\n"
     "   assert(bo && bo->gem_handle == 0);\n"
     "\n"
     "   *bo = (struct tu_bo) {\n"
     "      .gem_handle = req.id,\n"
     "      .size = info_req.size,\n"
     "      .iova = info_req.gpuaddr,\n"
     "      .map = host_ptr,\n"
     "      .name = tu_debug_bos_add(dev, info_req.size, \"host_ptr\"),\n"
     "      .refcnt = 1,\n"
     "      .shared_fd = -1,\n"
     "   };\n"
     "   bo->host_ptr = true;\n"
     "   bo->never_unmap = true;\n"
     "\n"
     "   tu_dump_bo_init(dev, bo);\n"
     "\n"
     "   *out_bo = bo;\n"
     "   return VK_SUCCESS;\n"
     "}\n"
     "\n"
     "static int\nkgsl_bo_export_dmabuf(struct tu_device *dev, struct tu_bo *bo)\n",
     "kgsl_bo_init_userptr(struct tu_device *dev,")

edit("tu_knl_kgsl.cc",
     "   tu_dump_bo_del(dev, bo);\n\n   if (bo->map) {\n      TU_RMV(bo_unmap, dev, bo);\n      munmap(bo->map, bo->size);\n   }\n",
     "   tu_dump_bo_del(dev, bo);\n\n   if (bo->map && !bo->host_ptr) {\n      TU_RMV(bo_unmap, dev, bo);\n      munmap(bo->map, bo->size);\n   }\n",
     "if (bo->map && !bo->host_ptr)")

edit("tu_knl_kgsl.cc",
     "      .bo_init_dmabuf = kgsl_bo_init_dmabuf,\n",
     "      .bo_init_dmabuf = kgsl_bo_init_dmabuf,\n"
     "      .bo_init_userptr = kgsl_bo_init_userptr,\n",
     ".bo_init_userptr = kgsl_bo_init_userptr,")

# --- tu_device.cc -------------------------------------------------------------------------------
edit("tu_device.cc",
     "      .EXT_external_memory_dma_buf = true,\n",
     "      .EXT_external_memory_dma_buf = true,\n"
     "      .EXT_external_memory_host = tu_physical_device_has_host_memory(device),\n",
     ".EXT_external_memory_host =")

edit("tu_device.cc",
     "   props->minPlacedMemoryMapAlignment = os_page_size;\n",
     "   props->minPlacedMemoryMapAlignment = os_page_size;\n"
     "\n"
     "   /* VK_EXT_external_memory_host */\n"
     "   props->minImportedHostPointerAlignment = os_page_size;\n",
     "props->minImportedHostPointerAlignment")

edit("tu_device.cc",
     "   if (fd_info && fd_info->handleType) {\n"
     "      assert(fd_info->handleType ==\n",
     "   const VkImportMemoryHostPointerInfoEXT *host_ptr_info =\n"
     "      vk_find_struct_const(pAllocateInfo->pNext,\n"
     "                           IMPORT_MEMORY_HOST_POINTER_INFO_EXT);\n"
     "\n"
     "   if (host_ptr_info && host_ptr_info->handleType) {\n"
     "      result = tu_bo_init_userptr(device, &mem->bo,\n"
     "                                  host_ptr_info->pHostPointer,\n"
     "                                  pAllocateInfo->allocationSize,\n"
     "                                  alloc_flags);\n"
     "   } else if (fd_info && fd_info->handleType) {\n"
     "      assert(fd_info->handleType ==\n",
     "IMPORT_MEMORY_HOST_POINTER_INFO_EXT);")

edit("tu_device.cc",
     "VKAPI_ATTR VkResult VKAPI_CALL\ntu_MapMemory2KHR(",
     "VKAPI_ATTR VkResult VKAPI_CALL\n"
     "tu_GetMemoryHostPointerPropertiesEXT(\n"
     "   VkDevice _device,\n"
     "   VkExternalMemoryHandleTypeFlagBits handleType,\n"
     "   const void *pHostPointer,\n"
     "   VkMemoryHostPointerPropertiesEXT *pMemoryHostPointerProperties)\n"
     "{\n"
     "   VK_FROM_HANDLE(tu_device, device, _device);\n"
     "   const struct tu_physical_device *pdev = device->physical_device;\n"
     "\n"
     "   if (handleType != VK_EXTERNAL_MEMORY_HANDLE_TYPE_HOST_ALLOCATION_BIT_EXT ||\n"
     "       !tu_physical_device_has_host_memory(pdev))\n"
     "      return vk_error(device, VK_ERROR_INVALID_EXTERNAL_HANDLE);\n"
     "\n"
     "   /* Coherent host-visible types only: the GPU snoops the CPU's caches. */\n"
     "   uint32_t bits = 0;\n"
     "   for (uint32_t i = 0; i < pdev->memory.non_lazy_type_count; i++) {\n"
     "      VkMemoryPropertyFlags f = pdev->memory.types[i];\n"
     "      if ((f & VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT) &&\n"
     "          (f & VK_MEMORY_PROPERTY_HOST_COHERENT_BIT))\n"
     "         bits |= 1u << i;\n"
     "   }\n"
     "   pMemoryHostPointerProperties->memoryTypeBits = bits;\n"
     "   return VK_SUCCESS;\n"
     "}\n"
     "\n"
     "VKAPI_ATTR VkResult VKAPI_CALL\ntu_MapMemory2KHR(",
     "tu_GetMemoryHostPointerPropertiesEXT(")

# --- imported application memory is not driver memory: keep it out of the heap budget ----------
edit("tu_device.cc",
     "   struct tu_memory_heap *mem_heap = &dev->physical_device->heap;\n"
     "   if (!vk_memory_budget_try_add(dev->physical_device->memory_budget, 0,\n",
     "   struct tu_memory_heap *mem_heap = &dev->physical_device->heap;\n"
     "   /* Application memory (VK_EXT_external_memory_host) is the application's\n"
     "    * own pages: not counted, or a runtime that imports gigabytes of its own\n"
     "    * memory runs every later allocation out of budget.\n"
     "    */\n"
     "   if (bo->host_ptr)\n"
     "      return VK_SUCCESS;\n"
     "   if (!vk_memory_budget_try_add(dev->physical_device->memory_budget, 0,\n",
     "if (bo->host_ptr)\n      return VK_SUCCESS;")
edit("tu_device.cc",
     "   if (mem->bo) {\n"
     "      vk_memory_budget_sub(device->physical_device->memory_budget, 0,\n"
     "                           mem->bo->size);\n",
     "   if (mem->bo) {\n"
     "      if (!mem->bo->host_ptr)\n"
     "         vk_memory_budget_sub(device->physical_device->memory_budget, 0,\n"
     "                              mem->bo->size);\n",
     "if (!mem->bo->host_ptr)\n         vk_memory_budget_sub")

# --- TU_CACHE_BUILD_ID: test builds share another build's shader cache ---------------------------
edit("tu_device.cc",
     "#else\n   return disk_cache_get_function_identifier(reinterpret_cast<void *>(tu_device_get_build_id), ctx);\n#endif\n",
     "#else\n"
     "   /* TU_CACHE_BUILD_ID=<hex>: hash these bytes instead of this library's\n"
     "    * build id, so a test build whose compiler is unchanged keeps another\n"
     "    * build's shader and pipeline caches (same key).\n"
     "    */\n"
     "   const char *env_id = getenv(\"TU_CACHE_BUILD_ID\");\n"
     "   if (env_id && *env_id && strlen(env_id) % 2 == 0) {\n"
     "      unsigned size = strlen(env_id) / 2;\n"
     "      auto data = static_cast<unsigned char *>(ralloc_size(NULL, size));\n"
     "      mesa_hex_to_bytes(data, env_id, size);\n"
     "      _mesa_blake3_update(ctx, data, size);\n"
     "      ralloc_free(data);\n"
     "      fprintf(stderr, \"TU_CACHE_BUILD_ID: cache key from build id %s\\n\", env_id);\n"
     "      return true;\n"
     "   }\n"
     "   return disk_cache_get_function_identifier(reinterpret_cast<void *>(tu_device_get_build_id), ctx);\n"
     "#endif\n",
     "TU_CACHE_BUILD_ID")

print("one_host_memory.py: done")
