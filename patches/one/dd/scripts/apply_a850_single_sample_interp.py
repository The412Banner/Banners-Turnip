from mesa_edit import replace

replace(
    'src/freedreno/ir3/ir3_shader.h',
    '   uint32_t alpha_to_coverage_enable;\n'
    '   uint32_t __pad_06_07[2];\n',
    '   uint32_t alpha_to_coverage_enable;\n'
    '   uint32_t msaa_enable;\n'
    '   uint32_t __pad_07;\n',
    'FS msaa_enable driver param',
)

replace(
    'src/freedreno/vulkan/tu_cmd_buffer.cc',
    '   tu_cs_emit(cs, cmd->vk.dynamic_graphics_state.ms.alpha_to_coverage_enable);\n'
    '   tu_cs_emit(cs, 0);\n'
    '   tu_cs_emit(cs, 0);\n',
    '   tu_cs_emit(cs, cmd->vk.dynamic_graphics_state.ms.alpha_to_coverage_enable);\n'
    '   STATIC_ASSERT(IR3_DP_FS(msaa_enable) == IR3_DP_FS_DYNAMIC + 2);\n'
    '   tu_cs_emit(cs, cmd->vk.dynamic_graphics_state.ms.rasterization_samples > 1);\n'
    '   tu_cs_emit(cs, 0);\n',
    'FS msaa_enable upload',
)

replace(
    'src/freedreno/vulkan/tu_shader.cc',
    '                             offset - IR3_DP_FS_DYNAMIC);\n'
    '\n'
    '      nir_def_replace(&instr->def, result);\n'
    '      return true;\n'
    '   }\n',
    '                             offset - IR3_DP_FS_DYNAMIC);\n'
    '\n'
    '      nir_def_replace(&instr->def, result);\n'
    '      return true;\n'
    '   }\n'
    '\n'
    '   case nir_intrinsic_load_barycentric_at_sample: {\n'
    '      if (dev->physical_device->dev_id.chip_id != UINT64_C(0x44051431) ||\n'
    '          !dev->compiler->info->props.load_shader_consts_via_preamble)\n'
    '         return false;\n'
    '\n'
    '      nir_intrinsic_instr *sample = nir_src_as_intrinsic(instr->src[0]);\n'
    '      if (sample && sample->intrinsic == nir_intrinsic_load_sample_id)\n'
    '         return false;\n'
    '\n'
    '      nir_def *msaa = nir_ine_imm(\n'
    '         b,\n'
    '         ir3_load_driver_ubo(b, 1, &shader->const_state.fdm_ubo,\n'
    '                             IR3_DP_FS(msaa_enable) - IR3_DP_FS_DYNAMIC),\n'
    '         0);\n'
    '\n'
    '      nir_def *centre = nir_imm_vec2(b, 0.0, 0.0);\n'
    '      nir_def *pos;\n'
    '      nir_push_if(b, msaa);\n'
    '      {\n'
    '         pos = nir_fadd_imm(\n'
    '            b, nir_load_sample_pos_from_id(b, 32, instr->src[0].ssa), -0.5);\n'
    '      }\n'
    '      nir_pop_if(b, NULL);\n'
    '      nir_def *offset = nir_if_phi(b, pos, centre);\n'
    '      nir_def *bary = nir_load_barycentric_at_offset(\n'
    '         b, instr->def.bit_size, offset,\n'
    '         .interp_mode = nir_intrinsic_interp_mode(instr));\n'
    '      nir_def_replace(&instr->def, bary);\n'
    '      return true;\n'
    '   }\n',
    'A850 interpolateAtSample at one rasterization sample',
)
