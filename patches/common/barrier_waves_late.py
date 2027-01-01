#!/usr/bin/env python3
"""A compute shader with a big workgroup and a barrier ends the whole game: "Compute shader (...) which has
workgroup barrier cannot be used because it's impossible to have enough concurrent waves", then exit(1).

ir3_get_reg_independent_max_waves() asks that while registers are given out. branchstack is only an upper bound
then: every break of an unrolled loop has a block of its own, and legalize takes the empty ones away. F1 2020
(CS_d7648724161700b2ea599764145607d2978a35e3, 32x1x32 threads) is reckoned with 34 and needs 4; 32 would have
fitted. The question moves to ir3_collect_info(), where branchstack is final, and register allocation counts on
all waves of the workgroup until then. A shader that really does not fit still ends the game, as before.
Shaders that passed the old question compile to the same as before. Found 2027-01-01, not upstream yet.

Does nothing once Mesa itself asks later. Run from the Mesa source root.
"""
import sys
from pathlib import Path

c, ra = Path("src/freedreno/ir3/ir3.c"), Path("src/freedreno/ir3/ir3_ra.c")
s, r = c.read_text(), ra.read_text()
TEXT = "impossible to have enough concurrent waves"

def function(text, name):
    i = text.index(f"\n{name}(")
    return i, text.index("\n}\n", i)

a, b = function(s, "ir3_get_reg_independent_max_waves")
if TEXT not in s[a:b]:
    print("[barrier-waves] this Mesa does not ask during register allocation: nothing to do")
    sys.exit(0)

def one(text, old, new, what):
    if text.count(old) != 1:
        sys.exit(f"[barrier-waves] {what}: found {text.count(old)} times, not once - rebase this script")
    return text.replace(old, new)

start = s.index("      /* If we have a compute shader that has a big workgroup, a barrier, and", a)
end = s.index("      /* Due to round_robin_errata we may be unable", start)
block = s[start:end]
if not (end < b and TEXT in block and "max_waves < waves_per_wg" in block and block.count("exit(1);") == 1):
    sys.exit("[barrier-waves] the question looks different - rebase this script")
s = s[:start] + s[end:]
s = one(s, "   info->max_waves = MIN2(reg_independent_max_waves, reg_dependent_max_waves);\n", """
   /* If we have a compute shader that has a big workgroup, a barrier, and
    * a branchstack which limits max_waves - this may result in a situation
    * when we cannot run concurrently all waves of the workgroup, which
    * would lead to a hang.
    *
    * Only asked here, when branchstack is final: during RA the blocks that
    * legalize removes still count, e.g. one for each break of an unrolled
    * loop.
    */
   if (ir3_shader_compute(v) && v->has_barrier &&
       reg_independent_max_waves <
          ir3_get_waves_per_wg(v, info->double_threadsize)) {
      mesa_loge(
         "Compute shader (%s) which has workgroup barrier cannot be used "
         "because it's impossible to have enough concurrent waves.",
         v->name);
      exit(1);
   }

   info->max_waves = MIN2(reg_independent_max_waves, reg_dependent_max_waves);
""", "ir3_collect_info")
r = one(r, """      ir3_get_reg_independent_max_waves(v, double_threadsize);
   unsigned reg_dependent_max_waves = ir3_get_reg_dependent_max_waves(
      v->compiler, v->type, reg_count, double_threadsize);
""", """      ir3_get_reg_independent_max_waves(v, double_threadsize);

   /* branchstack is an upper bound until legalize, and with a barrier all
    * waves of a workgroup have to fit in the end.
    */
   if (ir3_shader_compute(v) && v->has_barrier) {
      reg_independent_max_waves = MAX2(
         reg_independent_max_waves, ir3_get_waves_per_wg(v, double_threadsize));
   }

   unsigned reg_dependent_max_waves = ir3_get_reg_dependent_max_waves(
      v->compiler, v->type, reg_count, double_threadsize);
""", "calc_target_full_pressure")
c.write_text(s)
ra.write_text(r)
print("[barrier-waves] the question about barriers and waves is asked after legalize")
