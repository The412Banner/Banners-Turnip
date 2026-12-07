from mesa_edit import replace

PATH = 'src/freedreno/ir3/ir3_nir.c'

replace(
    PATH,
    'static bool\n'
    'ir3_nir_lower_subgroup_id_cs(nir_shader *nir, struct ir3_shader *shader)\n',
    'static bool\n'
    'ir3_nir_cs_reads_fiber_order(nir_shader *nir)\n'
    '{\n'
    '   nir_foreach_function_impl (impl, nir) {\n'
    '      nir_foreach_block (block, impl) {\n'
    '         nir_foreach_instr (instr, block) {\n'
    '            if (instr->type != nir_instr_type_intrinsic)\n'
    '               continue;\n'
    '\n'
    '            switch (nir_instr_as_intrinsic(instr)->intrinsic) {\n'
    '            case nir_intrinsic_ballot:\n'
    '            case nir_intrinsic_ballot_relaxed:\n'
    '            case nir_intrinsic_inverse_ballot:\n'
    '            case nir_intrinsic_elect:\n'
    '            case nir_intrinsic_first_invocation:\n'
    '            case nir_intrinsic_last_invocation:\n'
    '            case nir_intrinsic_read_invocation:\n'
    '            case nir_intrinsic_read_invocation_cond_ir3:\n'
    '            case nir_intrinsic_read_getlast_ir3:\n'
    '            case nir_intrinsic_shuffle:\n'
    '            case nir_intrinsic_shuffle_xor:\n'
    '            case nir_intrinsic_shuffle_up:\n'
    '            case nir_intrinsic_shuffle_down:\n'
    '            case nir_intrinsic_shuffle_xor_uniform_ir3:\n'
    '            case nir_intrinsic_shuffle_up_uniform_ir3:\n'
    '            case nir_intrinsic_shuffle_down_uniform_ir3:\n'
    '            case nir_intrinsic_rotate:\n'
    '            case nir_intrinsic_inclusive_scan:\n'
    '            case nir_intrinsic_exclusive_scan:\n'
    '            case nir_intrinsic_reduce_clusters_ir3:\n'
    '            case nir_intrinsic_inclusive_scan_clusters_ir3:\n'
    '            case nir_intrinsic_exclusive_scan_clusters_ir3:\n'
    '               return true;\n'
    '            default:\n'
    '               break;\n'
    '            }\n'
    '         }\n'
    '      }\n'
    '   }\n'
    '\n'
    '   return false;\n'
    '}\n'
    '\n'
    'static bool\n'
    'ir3_nir_lower_subgroup_id_cs(nir_shader *nir, struct ir3_shader *shader)\n',
    'A850 compute fiber order scan',
)

replace(
    PATH,
    '      if (s->info.derivative_group == DERIVATIVE_GROUP_LINEAR)\n'
    '         shader->cs.force_linear_dispatch = true;\n',
    '      if (s->info.derivative_group == DERIVATIVE_GROUP_LINEAR)\n'
    '         shader->cs.force_linear_dispatch = true;\n'
    '\n'
    '      if (compiler->dev_id->chip_id == UINT64_C(0x44051431) &&\n'
    '          s->info.derivative_group == DERIVATIVE_GROUP_NONE &&\n'
    '          ir3_nir_cs_reads_fiber_order(s))\n'
    '         shader->cs.force_linear_dispatch = true;\n',
    'A850 linear compute dispatch for subgroup order',
)
