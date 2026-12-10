#!/usr/bin/env python3
"""KGSL sparse bind: retry in smaller parts instead of losing the device on ENOMEM.

CONTROL Resonant on the Odin 3 Portal (Adreno 830) lost the device during level loads with
IOCTL_KGSL_GPU_AUX_COMMAND (sparse bind) failing with errno 12 (Out of memory) for one bind of
1360 ranges while 3.4 GB was still free. Turnip treats any failure as device lost. With this, a bind
that fails with ENOMEM is sent again in parts of at most 256 ranges (only the first part waits on
the sync object; all parts go to the same context in order), each part retried on ENOMEM up to 40
times, 2.5 ms apart. A bind that goes through the first time runs exactly as before, so games that
never hit the error see no change. Other errors still lose the device.

All or nothing: if Mesa changed the bind loop, the tree is left untouched (GitHub warning).
"""
from pathlib import Path

from _dgc_common import need_mesa, warn

NAME = "kgsl_bind_retry.py"
need_mesa(NAME)
P = Path("src/freedreno/vulkan/tu_knl_kgsl.cc")
s = P.read_text()

OLD = """         ret = safe_ioctl(queue->device->physical_device->local_fd,
                          IOCTL_KGSL_GPU_AUX_COMMAND, &req);

         if (ret) {
            const int error = errno;
            kgsl_syncobj_destroy(&wait_sync);
            result = vk_device_set_lost(&queue->device->vk, "bind submit failed: %s\\n", strerror(error));
            goto fail_submit;
         }

         timestamp = req.timestamp;
         i++;
"""
NEW = """         ret = safe_ioctl(queue->device->physical_device->local_fd,
                          IOCTL_KGSL_GPU_AUX_COMMAND, &req);
         int error = ret ? errno : 0;

         if (!ret) {
            timestamp = req.timestamp;
         } else if (error == ENOMEM) {
            /* Banners-Turnip (patches/dgc/kgsl_bind_retry.py): only after the bind above failed with
             * ENOMEM. Send it again in parts of at most 256 ranges, each retried for up to 100 ms.
             */
            mesa_logw("kgsl: sparse bind of %llu ranges failed with ENOMEM, retrying in parts",
                      (unsigned long long) bind->numranges);
            const uint64_t max_ranges = 256;
            uint64_t done = 0;
            ret = 0;
            while (!ret && done < bind->numranges) {
               struct kgsl_gpu_aux_command_bind part = *bind;
               const uint64_t count = MIN2(bind->numranges - done, max_ranges);
               part.rangeslist = bind->rangeslist + done * bind->rangesize;
               part.numranges = count;
               const bool part_sync = do_sync && done == 0;

               struct kgsl_gpu_aux_command_generic part_aux = {
                  .priv = reinterpret_cast<uintptr_t>(&part),
                  .size = sizeof(part),
                  .type = KGSL_GPU_AUX_COMMAND_BIND,
               };
               struct kgsl_gpu_aux_command part_req = req;
               part_req.flags = KGSL_GPU_AUX_COMMAND_BIND | (part_sync ? KGSL_GPU_AUX_COMMAND_SYNC : 0);
               part_req.cmdlist = reinterpret_cast<uintptr_t>(&part_aux);
               part_req.numsyncs = part_sync ? 1 : 0;

               for (unsigned tries = 0;; tries++) {
                  ret = safe_ioctl(queue->device->physical_device->local_fd,
                                   IOCTL_KGSL_GPU_AUX_COMMAND, &part_req);
                  error = ret ? errno : 0;
                  if (!ret || error != ENOMEM || tries >= 40)
                     break;
                  usleep(2500);
               }
               if (!ret) {
                  timestamp = part_req.timestamp;
                  done += count;
               }
            }
         }

         if (ret) {
            kgsl_syncobj_destroy(&wait_sync);
            result = vk_device_set_lost(&queue->device->vk, "bind submit failed: %s\\n", strerror(error));
            goto fail_submit;
         }

         i++;
"""
if "retrying in parts" in s:
    print(f"{NAME}: already applied")
    raise SystemExit(0)
if s.count(OLD) != 1:
    warn(NAME, f"KGSL bind loop changed upstream ({s.count(OLD)} matches)")
s = s.replace(OLD, NEW, 1)
if "#include <unistd.h>" not in s:
    inc = "#include <sys/mman.h>\n"
    if s.count(inc) != 1:
        warn(NAME, "include anchor not found")
    s = s.replace(inc, inc + "#include <unistd.h>\n", 1)
P.write_text(s)
print(f"{NAME}: KGSL sparse binds retried in 256-range parts after ENOMEM")
