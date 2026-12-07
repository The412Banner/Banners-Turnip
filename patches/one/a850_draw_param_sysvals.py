#!/usr/bin/env python3
"""
Adreno 850: base vertex, base instance and draw index as vertex shader input registers.

The A850 SQE no longer writes the draw parameters of indirect draws into the driver-param
constants named by CP_DRAW_INDIRECT_MULTI DST_OFF, so gl_BaseVertex / gl_BaseInstance /
gl_DrawID read stale constants (SV_InstanceID in DXVK / vkd3d-proton comes out wrong:
CTS dEQP-VK.draw.renderpass.shader_draw_parameters.* fail, light sprites drawn in the wrong
places in games).

The Qualcomm driver (V@0891.9, Red Magic 12 Pro, recorded with DriverLab on 2026-12-07)
does not use DST_OFF at all: it programs register 0xa00a with the VS registers the hardware
fills per draw (indirect draws included):
   bits  7:0  draw index      bits 15:8  base vertex
   bits 23:16 base instance   bits 31:24 unused (0xfc)
(0xfcfcfcfc for every shader that reads none of them: 1139 of 1143 recorded draws.)

This does the same on the A850 (chip ID 0x44051431): ir3 loads the three values as VS
sysval inputs instead of driver params, and Turnip writes their register IDs to 0xa00a.
Replaces DD-Turnip's tu/0004 workaround (copies + cache invalidate per indirect call).
Run from the Mesa tree.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "dd" / "scripts"))
from mesa_edit import replace  # noqa: E402

# ir3: one flag for the whole process (one GPU per process on Android / KGSL).
replace(
    "src/freedreno/ir3/ir3_compiler.h",
    "struct ir3_compiler {\n",
    "/* Adreno 850: draw parameters come from VS input registers (register 0xa00a). */\n"
    "extern bool ir3_a850_draw_param_sysvals;\n"
    "\n"
    "struct ir3_compiler {\n",
    "A850 draw-param sysval flag (declaration)",
)

replace(
    "src/freedreno/ir3/ir3_compiler.c",
    "   compiler->gen = fd_dev_gen(dev_id);\n",
    "   compiler->gen = fd_dev_gen(dev_id);\n"
    "   if (dev_id->chip_id == UINT64_C(0x44051431))\n"
    "      ir3_a850_draw_param_sysvals = true;\n",
    "A850 draw-param sysval flag (set)",
)

replace(
    "src/freedreno/ir3/ir3_compiler.c",
    "struct ir3_compiler *\nir3_compiler_create(",
    "bool ir3_a850_draw_param_sysvals = false;\n"
    "\n"
    "struct ir3_compiler *\nir3_compiler_create(",
    "A850 draw-param sysval flag (definition)",
)

replace(
    "src/freedreno/ir3/ir3_context.h",
    "   struct ir3_instruction *vertex_id, *instance_id, *view_index;\n",
    "   struct ir3_instruction *vertex_id, *instance_id, *view_index;\n"
    "   struct ir3_instruction *dp_base_vertex, *dp_base_instance, *dp_draw_id;\n",
    "A850 draw-param sysval inputs (context)",
)

NIR = "src/freedreno/ir3/ir3_compiler_nir.c"
replace(
    NIR,
    "   case nir_intrinsic_load_base_vertex:\n"
    "   case nir_intrinsic_load_first_vertex:\n"
    "      dst[0] = create_driver_param(ctx, IR3_DP_VS(vtxid_base));\n"
    "      break;\n",
    "   case nir_intrinsic_load_base_vertex:\n"
    "   case nir_intrinsic_load_first_vertex:\n"
    "      if (ir3_a850_draw_param_sysvals && ctx->so->type == MESA_SHADER_VERTEX) {\n"
    "         if (!ctx->dp_base_vertex)\n"
    "            ctx->dp_base_vertex =\n"
    "               create_sysval_input(ctx, SYSTEM_VALUE_BASE_VERTEX, 0x1);\n"
    "         dst[0] = ctx->dp_base_vertex;\n"
    "         break;\n"
    "      }\n"
    "      dst[0] = create_driver_param(ctx, IR3_DP_VS(vtxid_base));\n"
    "      break;\n",
    "A850 base vertex from a VS input register",
)
replace(
    NIR,
    "   case nir_intrinsic_load_draw_id:\n"
    "      dst[0] = create_driver_param(ctx, IR3_DP_VS(draw_id));\n"
    "      break;\n",
    "   case nir_intrinsic_load_draw_id:\n"
    "      if (ir3_a850_draw_param_sysvals && ctx->so->type == MESA_SHADER_VERTEX) {\n"
    "         if (!ctx->dp_draw_id)\n"
    "            ctx->dp_draw_id =\n"
    "               create_sysval_input(ctx, SYSTEM_VALUE_DRAW_ID, 0x1);\n"
    "         dst[0] = ctx->dp_draw_id;\n"
    "         break;\n"
    "      }\n"
    "      dst[0] = create_driver_param(ctx, IR3_DP_VS(draw_id));\n"
    "      break;\n",
    "A850 draw index from a VS input register",
)
replace(
    NIR,
    "   case nir_intrinsic_load_base_instance:\n"
    "      dst[0] = create_driver_param(ctx, IR3_DP_VS(instid_base));\n"
    "      break;\n",
    "   case nir_intrinsic_load_base_instance:\n"
    "      if (ir3_a850_draw_param_sysvals && ctx->so->type == MESA_SHADER_VERTEX) {\n"
    "         if (!ctx->dp_base_instance)\n"
    "            ctx->dp_base_instance =\n"
    "               create_sysval_input(ctx, SYSTEM_VALUE_BASE_INSTANCE, 0x1);\n"
    "         dst[0] = ctx->dp_base_instance;\n"
    "         break;\n"
    "      }\n"
    "      dst[0] = create_driver_param(ctx, IR3_DP_VS(instid_base));\n"
    "      break;\n",
    "A850 base instance from a VS input register",
)

# The three values are no longer driver params on the A850 (no constant space, and the
# lowering to UBO leaves them alone).
replace(
    "src/freedreno/ir3/ir3_nir.c",
    "   param_info->extra_size = 0;\n"
    "   switch (intr->intrinsic) {\n",
    "   param_info->extra_size = 0;\n"
    "   if (ir3_a850_draw_param_sysvals && shader->info.stage == MESA_SHADER_VERTEX &&\n"
    "       (intr->intrinsic == nir_intrinsic_load_base_vertex ||\n"
    "        intr->intrinsic == nir_intrinsic_load_first_vertex ||\n"
    "        intr->intrinsic == nir_intrinsic_load_base_instance ||\n"
    "        intr->intrinsic == nir_intrinsic_load_draw_id))\n"
    "      return false;\n"
    "   switch (intr->intrinsic) {\n",
    "A850 draw params are not driver params",
)

# The values live in VS input registers now, which are not set while the preamble runs:
# keep their loads out of the preamble on the A850 (nir_opt_preamble moves them when
# drawid_uniform is set, which is right only for the driver-param constant path).
replace(
    "src/freedreno/ir3/ir3_nir_opt_preamble.c",
    "      .drawid_uniform = true,\n",
    "      .drawid_uniform = !(ir3_a850_draw_param_sysvals &&\n"
    "                          nir->info.stage == MESA_SHADER_VERTEX),\n",
    "A850 draw params stay out of the preamble",
)

# Turnip: register IDs into 0xa00a for every VS (0xfcfcfcfc when unused).
SH = "src/freedreno/vulkan/tu_shader.cc"
replace(
    SH,
    "                  A6XX_VFD_CNTL_1_REGID4VIEWID(viewid_regid));\n"
    "}\n"
    "TU_GENX(tu6_emit_vs);\n",
    "                  A6XX_VFD_CNTL_1_REGID4VIEWID(viewid_regid));\n"
    "\n"
    "   if (CHIP == A8XX && ir3_a850_draw_param_sysvals) {\n"
    "      /* A850 register 0xa00a (not in a6xx.xml yet): VS registers for draw index,\n"
    "       * base vertex and base instance, as the Qualcomm driver programs it.\n"
    "       */\n"
    "      tu_cs_emit_pkt4(cs, 0xa00a, 1);\n"
    "      tu_cs_emit(cs, ir3_find_sysval_regid(vs, SYSTEM_VALUE_DRAW_ID) |\n"
    "                     ir3_find_sysval_regid(vs, SYSTEM_VALUE_BASE_VERTEX) << 8 |\n"
    "                     ir3_find_sysval_regid(vs, SYSTEM_VALUE_BASE_INSTANCE) << 16 |\n"
    "                     regid(63, 0) << 24);\n"
    "   }\n"
    "}\n"
    "TU_GENX(tu6_emit_vs);\n",
    "A850 0xa00a draw-param register IDs",
)
replace(
    SH,
    "   const unsigned xs_size = 128;\n",
    "   const unsigned xs_size = 136; /* + A850 0xa00a */\n",
    "room for the A850 0xa00a write",
)
# VFD_CNTL_6 bit 1 enables the 0xa00a registers (Qualcomm: 0xfc02 exactly in the draws
# that use them, 0xfc00 in all 1615 others; byte 1 = 0xfc). The VS state cannot reach this
# FS-state register, so on the A850 it is always on; with 0xa00a = 0xfcfcfcfc (no VS reads)
# the hardware has nothing to write.
replace(
    SH,
    "   tu_cs_emit(cs, COND(fs && fs->reads_primid, A6XX_VFD_CNTL_6_PRIMID4PSEN));\n",
    "   tu_cs_emit(cs, COND(fs && fs->reads_primid, A6XX_VFD_CNTL_6_PRIMID4PSEN) |\n"
    "                  COND(CHIP == A8XX && ir3_a850_draw_param_sysvals,\n"
    "                       (1u << 1) | (0xfcu << 8)));\n",
    "A850 VFD_CNTL_6 draw-param enable",
)

print("a850_draw_param_sysvals.py: done")
