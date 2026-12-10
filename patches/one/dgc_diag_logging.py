#!/usr/bin/env python3
"""TEST BUILD ONLY (Banners-AIO DGC test): always log Vulkan errors and KGSL submit/bind failures.

Release Mesa prints vk_error / device-lost messages only in debug builds (MESA_VK_LOG) or when an
app installs a debug messenger; vkd3d-proton does neither, so a lost device on KGSL left no reason
anywhere. This turns the instance's debug logging on (messages go to logcat tag MESA) and adds an
explicit mesa_loge with errno and the bind size for the KGSL GPU_COMMAND / GPU_AUX_COMMAND (sparse
bind) failures. Run from the Mesa source root after dgc_mr46204.py.
"""
import sys
from pathlib import Path

NAME = "dgc_diag_logging.py"

def edit(path, old, new, what):
    p = Path(path)
    s = p.read_text()
    if s.count(old) != 1:
        sys.exit(f"{NAME}: {what}: expected 1 match in {path}, found {s.count(old)}")
    p.write_text(s.replace(old, new, 1))
    print(f"{NAME}: {what}")

edit("src/freedreno/vulkan/tu_device.cc",
     "   instance->vk.physical_devices.try_create_for_drm =\n      tu_physical_device_try_create;\n",
     "   /* Banners-AIO DGC test: always log vk_error / device-lost messages (logcat tag MESA). */\n"
     "   instance->vk.enable_debug_logging = true;\n"
     "   instance->vk.physical_devices.try_create_for_drm =\n      tu_physical_device_try_create;\n",
     "instance debug logging on")

edit("src/freedreno/vulkan/tu_knl_kgsl.cc",
     "      if (ret) {\n"
     "         kgsl_syncobj_destroy(&wait_sync);\n"
     "         result = vk_device_set_lost(&queue->device->vk, \"submit failed: %s\\n\", strerror(error));\n",
     "      if (ret) {\n"
     "         mesa_loge(\"tu-diag: IOCTL_KGSL_GPU_COMMAND failed: errno %d (%s), numcmds %u, numsyncs %u\",\n"
     "                   error, strerror(error), (unsigned) req.numcmds, (unsigned) req.numsyncs);\n"
     "         kgsl_syncobj_destroy(&wait_sync);\n"
     "         result = vk_device_set_lost(&queue->device->vk, \"submit failed: %s\\n\", strerror(error));\n",
     "log GPU_COMMAND failures")

edit("src/freedreno/vulkan/tu_knl_kgsl.cc",
     "         if (ret) {\n"
     "            const int error = errno;\n"
     "            kgsl_syncobj_destroy(&wait_sync);\n"
     "            result = vk_device_set_lost(&queue->device->vk, \"bind submit failed: %s\\n\", strerror(error));\n",
     "         if (ret) {\n"
     "            const int error = errno;\n"
     "            mesa_loge(\"tu-diag: IOCTL_KGSL_GPU_AUX_COMMAND (sparse bind) failed: errno %d (%s), \"\n"
     "                      \"bind %u of %u, numranges %llu, rangesize %llu, target %u, sync %d\",\n"
     "                      error, strerror(error), i,\n"
     "                      (unsigned) util_dynarray_num_elements(&submit->bind_cmds, struct kgsl_gpu_aux_command_bind),\n"
     "                      (unsigned long long) bind->numranges, (unsigned long long) bind->rangesize,\n"
     "                      bind->target, do_sync);\n"
     "            kgsl_syncobj_destroy(&wait_sync);\n"
     "            result = vk_device_set_lost(&queue->device->vk, \"bind submit failed: %s\\n\", strerror(error));\n",
     "log sparse bind failures")

edit("src/freedreno/vulkan/tu_knl_kgsl.cc",
     "      return vk_errorf(dev, VK_ERROR_OUT_OF_DEVICE_MEMORY,\n"
     "                       \"GPUMEM_BIND_RANGES failed (%s)\", strerror(errno));\n",
     "      const int error = errno;\n"
     "      mesa_loge(\"tu-diag: IOCTL_KGSL_GPUMEM_BIND_RANGES (sparse vma map) failed: errno %d (%s)\",\n"
     "                error, strerror(error));\n"
     "      return vk_errorf(dev, VK_ERROR_OUT_OF_DEVICE_MEMORY,\n"
     "                       \"GPUMEM_BIND_RANGES failed (%s)\", strerror(error));\n",
     "log sparse vma map failures")
print(f"{NAME}: done (test build diagnostics)")
