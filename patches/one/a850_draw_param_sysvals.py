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

# Direct draws: the hardware fills the 0xa00a registers only for CP_DRAW_INDIRECT_MULTI, so
# a direct draw whose VS reads base vertex / base instance / draw index goes through a one-draw indirect
# packet with its arguments in command memory, as the Qualcomm driver does (its
# shader_draw_parameters.base_vertex.draw uses CP_DRAW_INDIRECT_MULTI DRAW_COUNT 1 stride 16;
# plain draws keep CP_DRAW_INDX_OFFSET). Multi-draws go out as ONE packet with DRAW_COUNT n,
# so the hardware numbers the draws (Qualcomm: draw_index.draw_indexed, DRAW_COUNT 3).
CMD = "src/freedreno/vulkan/tu_cmd_buffer.cc"
# Mesa 7f2a03c1 (2026-12-22) made tu6_emit_vs_params a template on the chip.
EMIT_VS_PARAMS = ("tu6_emit_vs_params<CHIP>"
                  if "tu6_emit_vs_params<CHIP>(" in Path(CMD).read_text() else "tu6_emit_vs_params")


def replace_cmd(old, new, what):
    replace(CMD, old.replace("@EMIT_VS_PARAMS@", EMIT_VS_PARAMS),
            new.replace("@EMIT_VS_PARAMS@", EMIT_VS_PARAMS), what)


HELPER = (
    "/* Adreno 850 (Banners-AIO): see a850_draw_param_sysvals.py. DST_OFF is always 0 on the\n"
    " * A850 (its SQE does not fill the driver params; the Qualcomm driver never sets it).\n"
    " */\n"
    "template <chip CHIP>\n"
    "static inline uint32_t\n"
    "tu_a850_dst_off(uint32_t dst_off)\n"
    "{\n"
    "   return (CHIP == A8XX && ir3_a850_draw_param_sysvals) ? 0 : dst_off;\n"
    "}\n"
    "\n"
    "static bool\n"
    "tu_a850_draw_as_indirect(struct tu_cmd_buffer *cmd)\n"
    "{\n"
    "   if (!ir3_a850_draw_param_sysvals)\n"
    "      return false;\n"
    "   const struct tu_shader *vs = cmd->state.shaders[MESA_SHADER_VERTEX];\n"
    "   if (!vs || !vs->variant)\n"
    "      return false;\n"
    "   return ir3_find_sysval_regid(vs->variant, SYSTEM_VALUE_BASE_VERTEX) != regid(63, 0) ||\n"
    "          ir3_find_sysval_regid(vs->variant, SYSTEM_VALUE_BASE_INSTANCE) != regid(63, 0) ||\n"
    "          ir3_find_sysval_regid(vs->variant, SYSTEM_VALUE_DRAW_ID) != regid(63, 0);\n"
    "}\n"
    "\n"
    "static uint32_t *\n"
    "tu_a850_alloc_draw_args(struct tu_cmd_buffer *cmd, uint32_t dwords, uint64_t *iova)\n"
    "{\n"
    "   struct tu_cs_memory mem;\n"
    "   const uint32_t vec4s = DIV_ROUND_UP(dwords, 4);\n"
    "   tu_cs_set_writeable(&cmd->sub_cs, true);\n"
    "   VkResult result = tu_cs_alloc(&cmd->sub_cs, vec4s, 4, &mem);\n"
    "   tu_cs_set_writeable(&cmd->sub_cs, false);\n"
    "   if (result != VK_SUCCESS) {\n"
    "      vk_command_buffer_set_error(&cmd->vk, result);\n"
    "      return NULL;\n"
    "   }\n"
    "   memset(mem.map, 0, vec4s * 4 * sizeof(uint32_t));\n"
    "   *iova = mem.iova;\n"
    "   return mem.map;\n"
    "}\n"
    "\n"
    "/* One CP_DRAW_INDIRECT_MULTI for all draws: the hardware numbers them (draw index). */\n"
    "template <chip CHIP>\n"
    "static void\n"
    "tu_a850_draw_indirect_args(struct tu_cmd_buffer *cmd, struct tu_cs *cs, bool indexed,\n"
    "                           uint64_t iova, uint32_t count)\n"
    "{\n"
    "   const uint32_t stride = (indexed ? 5 : 4) * sizeof(uint32_t);\n"
    "   /* DST_OFF stays 0 (the A850 SQE does not fill the driver params; the Qualcomm\n"
    "    * driver never sets it): draw_id_offset goes in with the direct-draw params.\n"
    "    */\n"
    "   const uint32_t dst_off = 0;\n"
    "   const uint32_t limit = MAX2((((1u << 20) - 1) * 4) / stride, 1u);\n"
    "   uint32_t remaining = count, draw_id_offset = 0;\n"
    "   do {\n"
    "      const uint32_t chunk = MIN2(remaining, limit);\n"
    "      @EMIT_VS_PARAMS@(cmd, NULL, 0, 0, 0, draw_id_offset);\n"
    "      if (draw_id_offset == 0) {\n"
    "         tu6_draw_common<CHIP>(cmd, cs, indexed, 0);\n"
    "      } else if (cmd->state.dirty & TU_CMD_DIRTY_VS_PARAMS) {\n"
    "         tu_cs_emit_pkt7(cs, CP_SET_DRAW_STATE, 3);\n"
    "         tu_cs_emit_draw_state(cs, TU_DRAW_STATE_VS_PARAMS, cmd->state.vs_params);\n"
    "         cmd->state.dirty &= ~TU_CMD_DIRTY_VS_PARAMS;\n"
    "      }\n"
    "      if (indexed) {\n"
    "         tu_cs_emit_pkt7(cs, CP_DRAW_INDIRECT_MULTI, 9);\n"
    "         tu_cs_emit(cs, tu_draw_initiator(cmd, DI_SRC_SEL_DMA));\n"
    "         tu_cs_emit(cs, A6XX_CP_DRAW_INDIRECT_MULTI_1_OPCODE(INDIRECT_OP_INDEXED) |\n"
    "                        A6XX_CP_DRAW_INDIRECT_MULTI_1_DST_OFF(dst_off));\n"
    "         tu_cs_emit(cs, chunk);\n"
    "         tu_cs_emit_qw(cs, cmd->state.index_va);\n"
    "         tu_cs_emit(cs, cmd->state.max_index_count);\n"
    "         tu_cs_emit_qw(cs, iova);\n"
    "         tu_cs_emit(cs, stride);\n"
    "      } else {\n"
    "         tu_cs_emit_pkt7(cs, CP_DRAW_INDIRECT_MULTI, 6);\n"
    "         tu_cs_emit(cs, tu_draw_initiator(cmd, DI_SRC_SEL_AUTO_INDEX));\n"
    "         tu_cs_emit(cs, A6XX_CP_DRAW_INDIRECT_MULTI_1_OPCODE(INDIRECT_OP_NORMAL) |\n"
    "                        A6XX_CP_DRAW_INDIRECT_MULTI_1_DST_OFF(dst_off));\n"
    "         tu_cs_emit(cs, chunk);\n"
    "         tu_cs_emit_qw(cs, iova);\n"
    "         tu_cs_emit(cs, stride);\n"
    "      }\n"
    "      remaining -= chunk;\n"
    "      iova += (uint64_t)chunk * stride;\n"
    "      draw_id_offset += chunk;\n"
    "   } while (remaining > 0);\n"
    "   trace_end_draw(&cmd->rp_trace, cs);\n"
    "}\n"
    "\n"
    "/* Multi-draws as the Qualcomm driver sends them (DriverLab recording): CP_DRAW_INDIRECT_MULTI\n"
    " * opcode 0x9 (VkMultiDrawInfoEXT entries, 8 bytes) or 0xa (VkMultiDrawIndexedInfoEXT\n"
    " * entries, 12 bytes) with the instance count and first instance in the packet. The\n"
    " * generic opcodes with DRAW_COUNT > 1 hung (device lost) with geometry / tessellation.\n"
    " */\n"
    "template <chip CHIP>\n"
    "static void\n"
    "tu_a850_draw_multi(struct tu_cmd_buffer *cmd, struct tu_cs *cs, bool indexed,\n"
    "                   uint64_t iova, uint32_t count, uint32_t instance_count,\n"
    "                   uint32_t first_instance)\n"
    "{\n"
    "   const uint32_t stride = (indexed ? 3 : 2) * sizeof(uint32_t);\n"
    "   const uint32_t limit = MAX2((((1u << 20) - 1) * 4) / stride, 1u);\n"
    "   uint32_t remaining = count, draw_id_offset = 0;\n"
    "   do {\n"
    "      const uint32_t chunk = MIN2(remaining, limit);\n"
    "      @EMIT_VS_PARAMS@(cmd, NULL, 0, 0, 0, draw_id_offset);\n"
    "      if (draw_id_offset == 0) {\n"
    "         tu6_draw_common<CHIP>(cmd, cs, indexed, 0);\n"
    "      } else if (cmd->state.dirty & TU_CMD_DIRTY_VS_PARAMS) {\n"
    "         tu_cs_emit_pkt7(cs, CP_SET_DRAW_STATE, 3);\n"
    "         tu_cs_emit_draw_state(cs, TU_DRAW_STATE_VS_PARAMS, cmd->state.vs_params);\n"
    "         cmd->state.dirty &= ~TU_CMD_DIRTY_VS_PARAMS;\n"
    "      }\n"
    "      if (indexed) {\n"
    "         tu_cs_emit_pkt7(cs, CP_DRAW_INDIRECT_MULTI, 11);\n"
    "         tu_cs_emit(cs, tu_draw_initiator(cmd, DI_SRC_SEL_DMA));\n"
    "         tu_cs_emit(cs, 0xa); /* multi-draw indexed, DST_OFF 0 */\n"
    "         tu_cs_emit(cs, chunk);\n"
    "         tu_cs_emit_qw(cs, cmd->state.index_va);\n"
    "         tu_cs_emit(cs, cmd->state.max_index_count);\n"
    "         tu_cs_emit_qw(cs, iova);\n"
    "         tu_cs_emit(cs, stride);\n"
    "         tu_cs_emit(cs, instance_count);\n"
    "         tu_cs_emit(cs, first_instance);\n"
    "      } else {\n"
    "         tu_cs_emit_pkt7(cs, CP_DRAW_INDIRECT_MULTI, 8);\n"
    "         tu_cs_emit(cs, tu_draw_initiator(cmd, DI_SRC_SEL_AUTO_INDEX));\n"
    "         tu_cs_emit(cs, 0x9); /* multi-draw, DST_OFF 0 */\n"
    "         tu_cs_emit(cs, chunk);\n"
    "         tu_cs_emit_qw(cs, iova);\n"
    "         tu_cs_emit(cs, stride);\n"
    "         tu_cs_emit(cs, instance_count);\n"
    "         tu_cs_emit(cs, first_instance);\n"
    "      }\n"
    "      remaining -= chunk;\n"
    "      iova += (uint64_t)chunk * stride;\n"
    "      draw_id_offset += chunk;\n"
    "   } while (remaining > 0);\n"
    "   trace_end_draw(&cmd->rp_trace, cs);\n"
    "}\n"
    "\n"
)
replace_cmd(
    "template <chip CHIP>\nVKAPI_ATTR void VKAPI_CALL\ntu_CmdDraw(VkCommandBuffer commandBuffer,\n",
    HELPER + "template <chip CHIP>\nVKAPI_ATTR void VKAPI_CALL\ntu_CmdDraw(VkCommandBuffer commandBuffer,\n",
    "A850 direct draws as indirect (helpers)",
)
replace_cmd(
    "   @EMIT_VS_PARAMS@(cmd, NULL, 0, firstVertex, firstInstance);\n"
    "\n"
    "   tu6_draw_common<CHIP>(cmd, cs, false, vertexCount);\n",
    "   if (CHIP == A8XX && tu_a850_draw_as_indirect(cmd)) {\n"
    "      uint64_t iova;\n"
    "      uint32_t *a = tu_a850_alloc_draw_args(cmd, 4, &iova);\n"
    "      if (!a)\n"
    "         return;\n"
    "      a[0] = vertexCount; a[1] = instanceCount; a[2] = firstVertex; a[3] = firstInstance;\n"
    "      tu_a850_draw_indirect_args<CHIP>(cmd, cs, false, iova, 1);\n"
    "      return;\n"
    "   }\n"
    "\n"
    "   @EMIT_VS_PARAMS@(cmd, NULL, 0, firstVertex, firstInstance);\n"
    "\n"
    "   tu6_draw_common<CHIP>(cmd, cs, false, vertexCount);\n",
    "A850 vkCmdDraw as indirect",
)
replace_cmd(
    "   @EMIT_VS_PARAMS@(cmd, NULL, 0, vertexOffset, firstInstance);\n"
    "\n"
    "   tu6_draw_common<CHIP>(cmd, cs, true, indexCount);\n",
    "   if (CHIP == A8XX && tu_a850_draw_as_indirect(cmd)) {\n"
    "      uint64_t iova;\n"
    "      uint32_t *a = tu_a850_alloc_draw_args(cmd, 5, &iova);\n"
    "      if (!a)\n"
    "         return;\n"
    "      a[0] = indexCount; a[1] = instanceCount; a[2] = firstIndex;\n"
    "      a[3] = (uint32_t)vertexOffset; a[4] = firstInstance;\n"
    "      tu_a850_draw_indirect_args<CHIP>(cmd, cs, true, iova, 1);\n"
    "      return;\n"
    "   }\n"
    "\n"
    "   @EMIT_VS_PARAMS@(cmd, NULL, 0, vertexOffset, firstInstance);\n"
    "\n"
    "   tu6_draw_common<CHIP>(cmd, cs, true, indexCount);\n",
    "A850 vkCmdDrawIndexed as indirect",
)
replace_cmd(
    "   uint32_t i = 0;\n"
    "   vk_foreach_multi_draw(draw, i, pVertexInfo, drawCount, stride) {\n"
    "      @EMIT_VS_PARAMS@(cmd, NULL, i, draw->firstVertex, firstInstance);\n",
    "   if (CHIP == A8XX && tu_a850_draw_as_indirect(cmd)) {\n"
    "      uint64_t iova;\n"
    "      uint32_t *a = tu_a850_alloc_draw_args(cmd, drawCount * 2, &iova);\n"
    "      if (!a)\n"
    "         return;\n"
    "      uint32_t j = 0;\n"
    "      vk_foreach_multi_draw(draw, j, pVertexInfo, drawCount, stride) {\n"
    "         a[j * 2 + 0] = draw->firstVertex; a[j * 2 + 1] = draw->vertexCount;\n"
    "      }\n"
    "      tu_a850_draw_multi<CHIP>(cmd, cs, false, iova, drawCount, instanceCount,\n"
    "                               firstInstance);\n"
    "      return;\n"
    "   }\n"
    "\n"
    "   uint32_t i = 0;\n"
    "   vk_foreach_multi_draw(draw, i, pVertexInfo, drawCount, stride) {\n"
    "      @EMIT_VS_PARAMS@(cmd, NULL, i, draw->firstVertex, firstInstance);\n",
    "A850 vkCmdDrawMultiEXT as one indirect",
)
replace_cmd(
    "   uint32_t i = 0;\n"
    "   vk_foreach_multi_draw_indexed(draw, i, pIndexInfo, drawCount, stride) {\n"
    "      int32_t vertexOffset = pVertexOffset ? *pVertexOffset : draw->vertexOffset;\n",
    "   if (CHIP == A8XX && tu_a850_draw_as_indirect(cmd)) {\n"
    "      uint64_t iova;\n"
    "      uint32_t *a = tu_a850_alloc_draw_args(cmd, drawCount * 3, &iova);\n"
    "      if (!a)\n"
    "         return;\n"
    "      uint32_t j = 0;\n"
    "      vk_foreach_multi_draw_indexed(draw, j, pIndexInfo, drawCount, stride) {\n"
    "         int32_t vo = pVertexOffset ? *pVertexOffset : draw->vertexOffset;\n"
    "         a[j * 3 + 0] = draw->firstIndex; a[j * 3 + 1] = draw->indexCount;\n"
    "         a[j * 3 + 2] = (uint32_t)vo;\n"
    "      }\n"
    "      tu_a850_draw_multi<CHIP>(cmd, cs, true, iova, drawCount, instanceCount,\n"
    "                               firstInstance);\n"
    "      return;\n"
    "   }\n"
    "\n"
    "   uint32_t i = 0;\n"
    "   vk_foreach_multi_draw_indexed(draw, i, pIndexInfo, drawCount, stride) {\n"
    "      int32_t vertexOffset = pVertexOffset ? *pVertexOffset : draw->vertexOffset;\n",
    "A850 vkCmdDrawMultiIndexedEXT as one indirect",
)

# Every CP_DRAW_INDIRECT_MULTI: DST_OFF 0 on the A850 (the constant upload decisions keep
# using dst_off; only the packet field changes).
_t = Path(CMD).read_text()
_n0 = _t.count("A6XX_CP_DRAW_INDIRECT_MULTI_1_DST_OFF(tu_a850_dst_off<CHIP>(")
if _n0 == 0:
    _a = _t.count("A6XX_CP_DRAW_INDIRECT_MULTI_1_DST_OFF(dst_off)")
    _b = _t.count("A6XX_CP_DRAW_INDIRECT_MULTI_1_DST_OFF(vs_params_offset(cmd))")
    if _a + _b < 5:
        sys.exit(f"{CMD}: only {_a + _b} CP_DRAW_INDIRECT_MULTI DST_OFF sites, layout changed")
    _t = _t.replace("A6XX_CP_DRAW_INDIRECT_MULTI_1_DST_OFF(dst_off)",
                    "A6XX_CP_DRAW_INDIRECT_MULTI_1_DST_OFF(tu_a850_dst_off<CHIP>(dst_off))")
    _t = _t.replace("A6XX_CP_DRAW_INDIRECT_MULTI_1_DST_OFF(vs_params_offset(cmd))",
                    "A6XX_CP_DRAW_INDIRECT_MULTI_1_DST_OFF(tu_a850_dst_off<CHIP>(vs_params_offset(cmd)))")
    Path(CMD).write_text(_t)
    print(f"{CMD}: A850 DST_OFF 0 at {_a + _b} CP_DRAW_INDIRECT_MULTI sites")
else:
    print(f"{CMD}: A850 DST_OFF 0 already present")

print("a850_draw_param_sysvals.py: done")
