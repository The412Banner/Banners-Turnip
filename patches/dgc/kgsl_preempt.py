#!/usr/bin/env python3
"""KGSL: other apps cannot interrupt the listed games inside a submission.

Halo Infinite on the Odin 3 Portal (Adreno 830) hung the chip while a match loaded or minutes later
(KGSL "Preemption Fault", "Fault id:2"). With preemption switched off in the kernel (sysfs) the same
matches ran. Asking the kernel for a style (KGSL_CONTEXT_PREEMPT_STYLE_RINGBUFFER, the first version of
this script) does nothing on this generation: KGSL stores the flag and never reads it
(adreno_gen8_preempt.c, qualcomm-linux/kgsl). The command processor has a switch of its own,
CP_SCOPE_CNTL, which Turnip already uses for performance queries: off before the first command buffer
of a submission, on again after the last one, so that other apps get their turn between submissions.
Measured with the kernel's own trace (adreno_preempt_trigger to adreno_preempt_done) on submissions of
157 ms while the screen was recorded: the longest wait of another app was 5 ms before and 142 ms with it.

Only with driconf tu_banners_dgc (the games in _dgc_common.GAMES) and on A7xx and newer.
TU_WHOLE_SUBMITS=0/1 overrides it.
All or nothing: if Mesa moved, the tree is left untouched (GitHub warning).
"""
import sys
from pathlib import Path

from _dgc_common import C_NAME, need_mesa, warn

NAME = "kgsl_preempt.py"
need_mesa(NAME)
V = Path("src/freedreno/vulkan")
# --always-off: for a tree without the option, on only with TU_WHOLE_SUBMITS=1 (own tests).
WHEN = "false" if "--always-off" in sys.argv else f"device->instance->drirc.misc.{C_NAME}"
if WHEN != "false" and C_NAME not in (V / "tu_drirc_gen.py").read_text():
    warn(NAME, "the option tu_banners_dgc is not there")

EDITS = {
    "tu_device.h": [(
        "   struct tu_cs_entry switch_away_amble_entry, switch_back_amble_entry;\n",
        "   struct tu_cs_entry switch_away_amble_entry, switch_back_amble_entry;\n"
        "   /* Around a submission no other context may interrupt (size 0: it may). */\n"
        "   struct tu_cs_entry whole_submit_begin_entry, whole_submit_end_entry;\n")],
    "tu_cmd_buffer.cc": [(
        """   device->autotune->init_reset_rp_hash_draw_state();

   return VK_SUCCESS;
}
""",
        f"""   if (device->physical_device->info->chip >= A7XX &&
       debug_get_bool_option("TU_WHOLE_SUBMITS", {WHEN})) {{
      for (bool begin : {{ true, false }}) {{
         result = tu_cs_begin_sub_stream(&device->sub_cs, 4, &preamble_cs);
         if (result != VK_SUCCESS)
            return vk_startup_errorf(device->instance, result, "whole submits");

         /* Without a thread named, the next submission hangs. */
         tu7_thread_control(&preamble_cs, CP_SET_THREAD_BR);
         tu_cs_emit_pkt7(&preamble_cs, CP_SCOPE_CNTL, 1);
         tu_cs_emit(&preamble_cs, CP_SCOPE_CNTL_0(.disable_preemption = begin,
                                                  .scope = INTERRUPTS).value);
         (begin ? device->whole_submit_begin_entry : device->whole_submit_end_entry) =
            tu_cs_end_sub_stream(&device->sub_cs, &preamble_cs);
      }}
   }}

   device->autotune->init_reset_rp_hash_draw_state();

   return VK_SUCCESS;
}}
""")],
    "tu_knl_kgsl.cc": [(
        """   if (submit->bind_cmds.size == 0) {
      struct kgsl_gpu_command req = {
""",
        """   if (submit->bind_cmds.size == 0) {
      if (queue->device->whole_submit_begin_entry.size) {
         kgsl_submit_add_entries(queue->device, submit, &queue->device->whole_submit_end_entry, 1);
         kgsl_submit_add_entries(queue->device, submit, &queue->device->whole_submit_begin_entry, 1);
         /* The last one to the front. */
         struct kgsl_command_object *cmds =
            static_cast<struct kgsl_command_object *>(submit->commands.data);
         const unsigned n = util_dynarray_num_elements(&submit->commands, struct kgsl_command_object);
         const struct kgsl_command_object first = cmds[n - 1];
         memmove(cmds + 1, cmds, (n - 1) * sizeof(*cmds));
         cmds[0] = first;
      }

      struct kgsl_gpu_command req = {
""")],
}
texts = {f: (V / f).read_text() for f in EDITS}
for f, edits in EDITS.items():
    for old, new in edits:
        if texts[f].count(old) != 1:
            warn(NAME, f"Mesa changed {f}")
        texts[f] = texts[f].replace(old, new, 1)
for f, t in texts.items():
    (V / f).write_text(t)
print(f"{NAME}: no other app interrupts the listed games inside a submission")
