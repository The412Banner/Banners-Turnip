#!/usr/bin/env python3
"""KGSL: other apps interrupt the listed games only between their submissions, not inside one.

Halo Infinite on the Odin 3 Portal (Adreno 830) hung the chip while a match loaded or minutes later
(KGSL "Fault id:2" without another error). In three snapshots of three runs the command processor had
last run commands of the third level, which generated commands use, and waves of several programs stood
at their end. With preemption switched off in the kernel (sysfs) the same matches ran. The kernel lets
a context choose its style of preemption; this asks for the one at the end of a submission.

Only with driconf tu_banners_dgc (the games in _dgc_common.GAMES). TU_KGSL_PREEMPT=0 (the kernel's
choice), 1 (between submissions) or 2 (also inside) overrides it.
All or nothing: if Mesa moved, the tree is left untouched (GitHub warning).
"""
from pathlib import Path

from _dgc_common import C_NAME, need_mesa, warn

NAME = "kgsl_preempt.py"
need_mesa(NAME)
P = Path("src/freedreno/vulkan/tu_knl_kgsl.cc")
s = P.read_text()
OLD = """              KGSL_CONTEXT_PREAMBLE,
   };

   int ret = safe_ioctl(dev->physical_device->local_fd, IOCTL_KGSL_DRAWCTXT_CREATE, &req);"""
NEW = f"""              KGSL_CONTEXT_PREAMBLE,
   }};

   const int style = debug_get_num_option(
      "TU_KGSL_PREEMPT", dev->instance->drirc.misc.{C_NAME}
                            ? KGSL_CONTEXT_PREEMPT_STYLE_RINGBUFFER
                            : KGSL_CONTEXT_PREEMPT_STYLE_DEFAULT);
   if (style == KGSL_CONTEXT_PREEMPT_STYLE_RINGBUFFER ||
       style == KGSL_CONTEXT_PREEMPT_STYLE_FINEGRAIN)
      req.flags |= style << KGSL_CONTEXT_PREEMPT_STYLE_SHIFT;

   int ret = safe_ioctl(dev->physical_device->local_fd, IOCTL_KGSL_DRAWCTXT_CREATE, &req);"""
if C_NAME not in Path("src/freedreno/vulkan/tu_drirc_gen.py").read_text():
    warn(NAME, "the option tu_banners_dgc is not there")
if s.count(OLD) != 1:
    warn(NAME, "Mesa changed how a context is made")
s = s.replace(OLD, NEW, 1)
if '#include "util/u_debug.h"' not in s and "debug_get_num_option" not in Path("src/util/u_debug.h").read_text():
    warn(NAME, "debug_get_num_option is gone")
P.write_text(s)
print(f"{NAME}: the listed games are interrupted only between their submissions")
