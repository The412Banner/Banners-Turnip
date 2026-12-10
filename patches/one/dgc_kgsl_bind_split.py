#!/usr/bin/env python3
"""TEST BUILD ONLY (Banners-AIO DGC test): KGSL sparse binds in smaller batches, retried on ENOMEM.

CONTROL Resonant on the Odin 3 Portal (Adreno 830) lost the device during level loads with
"IOCTL_KGSL_GPU_AUX_COMMAND (sparse bind) failed: errno 12 (Out of memory)" for one bind of
1360 ranges, while the game's GPU memory doubled in seconds (2 -> 4 GB) and 3.4 GB was still free.
Turnip sends each bind command as one AUX command and treats any failure as device lost.
This sends at most 256 ranges per AUX command (only the first part waits on the sync object;
all parts go to the same context in order) and retries a part that fails with ENOMEM up to 40
times, 2.5 ms apart, so memory reclaim can catch up. Other errors still lose the device.
Run from the Mesa source root after dgc_diag_logging.py.
"""
import sys
from pathlib import Path

NAME = "dgc_kgsl_bind_split.py"
P = Path("src/freedreno/vulkan/tu_knl_kgsl.cc")
s = P.read_text()

OLD = """         struct kgsl_gpu_aux_command_generic aux = {
            .priv = reinterpret_cast<uintptr_t>(bind),
            .size = sizeof(*bind),
            .type = KGSL_GPU_AUX_COMMAND_BIND,
         };

         uint32_t flags = KGSL_GPU_AUX_COMMAND_BIND;
         if (do_sync)
            flags |= KGSL_GPU_AUX_COMMAND_SYNC;

         struct kgsl_gpu_aux_command req = {
            .flags = flags,
            .cmdlist = reinterpret_cast<uintptr_t>(&aux),
            .cmdsize = sizeof(aux),
            .numcmds = 1,
            .synclist = reinterpret_cast<uintptr_t>(&sync),
            .syncsize = sizeof(sync),
            .numsyncs = do_sync ? 1 : 0,
            .context_id = queue->msm_queue_id,
         };
         ret = safe_ioctl(queue->device->physical_device->local_fd,
                          IOCTL_KGSL_GPU_AUX_COMMAND, &req);

         if (ret) {
            const int error = errno;
            mesa_loge("tu-diag: IOCTL_KGSL_GPU_AUX_COMMAND (sparse bind) failed: errno %d (%s), "
                      "bind %u of %u, numranges %llu, rangesize %llu, target %u, sync %d",
                      error, strerror(error), i,
                      (unsigned) util_dynarray_num_elements(&submit->bind_cmds, struct kgsl_gpu_aux_command_bind),
                      (unsigned long long) bind->numranges, (unsigned long long) bind->rangesize,
                      bind->target, do_sync);
            kgsl_syncobj_destroy(&wait_sync);
            result = vk_device_set_lost(&queue->device->vk, "bind submit failed: %s\\n", strerror(error));
            goto fail_submit;
         }

         timestamp = req.timestamp;
         i++;
"""
NEW = """         /* Banners-AIO DGC test: at most 256 ranges per AUX command, ENOMEM retried. */
         const uint64_t max_ranges = 256;
         uint64_t done = 0;
         do {
            struct kgsl_gpu_aux_command_bind part = *bind;
            const uint64_t count = MIN2(bind->numranges - done, max_ranges);
            part.rangeslist = bind->rangeslist + done * bind->rangesize;
            part.numranges = count;
            const bool part_sync = do_sync && done == 0;

            struct kgsl_gpu_aux_command_generic aux = {
               .priv = reinterpret_cast<uintptr_t>(&part),
               .size = sizeof(part),
               .type = KGSL_GPU_AUX_COMMAND_BIND,
            };

            uint32_t flags = KGSL_GPU_AUX_COMMAND_BIND;
            if (part_sync)
               flags |= KGSL_GPU_AUX_COMMAND_SYNC;

            struct kgsl_gpu_aux_command req = {
               .flags = flags,
               .cmdlist = reinterpret_cast<uintptr_t>(&aux),
               .cmdsize = sizeof(aux),
               .numcmds = 1,
               .synclist = reinterpret_cast<uintptr_t>(&sync),
               .syncsize = sizeof(sync),
               .numsyncs = part_sync ? 1 : 0,
               .context_id = queue->msm_queue_id,
            };

            int error = 0;
            unsigned tries = 0;
            for (;;) {
               ret = safe_ioctl(queue->device->physical_device->local_fd,
                                IOCTL_KGSL_GPU_AUX_COMMAND, &req);
               error = ret ? errno : 0;
               if (!ret || error != ENOMEM || ++tries > 40)
                  break;
               usleep(2500);
            }
            if (!ret && tries)
               mesa_logw("tu-diag: sparse bind part (%llu ranges) went through after %u ENOMEM retries",
                         (unsigned long long) count, tries);

            if (ret) {
               mesa_loge("tu-diag: IOCTL_KGSL_GPU_AUX_COMMAND (sparse bind) failed: errno %d (%s), "
                         "bind %u of %u, part %llu-%llu of %llu ranges, rangesize %llu, target %u, sync %d, retries %u",
                         error, strerror(error), i,
                         (unsigned) util_dynarray_num_elements(&submit->bind_cmds, struct kgsl_gpu_aux_command_bind),
                         (unsigned long long) done, (unsigned long long) (done + count),
                         (unsigned long long) bind->numranges, (unsigned long long) bind->rangesize,
                         bind->target, part_sync, tries);
               kgsl_syncobj_destroy(&wait_sync);
               result = vk_device_set_lost(&queue->device->vk, "bind submit failed: %s\\n", strerror(error));
               goto fail_submit;
            }

            timestamp = req.timestamp;
            done += count;
         } while (done < bind->numranges);
         i++;
"""
if s.count(OLD) != 1:
    sys.exit(f"{NAME}: bind loop not found as expected ({s.count(OLD)} matches) - run after dgc_diag_logging.py")
s = s.replace(OLD, NEW, 1)
if "#include <unistd.h>" not in s:
    s = s.replace("#include <sys/mman.h>\n", "#include <sys/mman.h>\n#include <unistd.h>\n", 1)
P.write_text(s)
print(f"{NAME}: KGSL sparse binds split into 256-range parts, ENOMEM retried (test build)")
