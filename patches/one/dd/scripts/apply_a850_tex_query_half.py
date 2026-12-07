from mesa_edit import replace

NIR = 'src/freedreno/ir3/ir3_compiler_nir.c'

replace(
    NIR,
    'static type_t\n'
    'get_tex_dest_type(nir_tex_instr *tex)\n',
    'static bool\n'
    'ir3_tex_query_half_dst(struct ir3_context *ctx, type_t type)\n'
    '{\n'
    '   return ctx->compiler->dev_id->chip_id == UINT64_C(0x44051431) &&\n'
    '          type_size(type) == 32;\n'
    '}\n'
    '\n'
    'static type_t\n'
    'get_tex_dest_type(nir_tex_instr *tex)\n',
    'A850 texture query half-dst helper',
)

replace(
    NIR,
    '   if (opc == OPC_GETLOD)\n'
    '      type = TYPE_S32;\n',
    '   if (opc == OPC_GETLOD)\n'
    '      type = TYPE_S32;\n'
    '\n'
    '   bool getlod_half = opc == OPC_GETLOD && tex->def.bit_size != 16 &&\n'
    '                      ir3_tex_query_half_dst(ctx, type);\n'
    '   if (getlod_half)\n'
    '      type = TYPE_S16;\n',
    'A850 getlod with a 16-bit destination',
)

replace(
    NIR,
    '      info.flags |= flags;\n'
    '      sam = emit_sam(ctx, opc, info, type, MASK(ncomp), col0, col1);\n'
    '   }\n',
    '      info.flags |= flags;\n'
    '      sam = emit_sam(ctx, opc, info, type, MASK(ncomp), col0, col1);\n'
    '      if (getlod_half)\n'
    '         sam->dsts[0]->flags |= IR3_REG_HALF;\n'
    '   }\n',
    'A850 getlod half register',
)

replace(
    NIR,
    '            b, ir3_COV(b, dst[i], TYPE_S32, half ? TYPE_F16 : TYPE_F32), 0,\n',
    '            b, ir3_COV(b, dst[i], getlod_half ? TYPE_S16 : TYPE_S32,\n'
    '                       half ? TYPE_F16 : TYPE_F32), 0,\n',
    'A850 getlod conversion from 16 bits',
)

replace(
    NIR,
    '   sam = emit_sam(ctx, OPC_GETINFO, info, dst_type, 1 << idx, NULL, NULL);\n'
    '\n'
    '   /* even though there is only one component, since it ends\n'
    '    * up in .y/.z/.w rather than .x, we need a split_dest()\n'
    '    */\n'
    '   ir3_split_dest(b, dst, sam, idx, 1);\n',
    '   bool half_dst = ir3_tex_query_half_dst(ctx, dst_type);\n'
    '   sam = emit_sam(ctx, OPC_GETINFO, info,\n'
    '                  half_dst ? half_type(dst_type) : dst_type, 1 << idx, NULL,\n'
    '                  NULL);\n'
    '   if (half_dst)\n'
    '      sam->dsts[0]->flags |= IR3_REG_HALF;\n'
    '\n'
    '   /* even though there is only one component, since it ends\n'
    '    * up in .y/.z/.w rather than .x, we need a split_dest()\n'
    '    */\n'
    '   ir3_split_dest(b, dst, sam, idx, 1);\n'
    '   if (half_dst)\n'
    '      dst[0] = ir3_COV(b, dst[0], half_type(dst_type), dst_type);\n',
    'A850 getinfo with a 16-bit destination',
)

replace(
    NIR,
    '   if (tex->sampler_dim != GLSL_SAMPLER_DIM_BUF) {\n'
    '      sam = emit_sam(ctx, OPC_GETSIZE, info, dst_type, 0b1111, lod, NULL);\n'
    '   } else {\n',
    '   bool half_dst = false;\n'
    '   if (tex->sampler_dim != GLSL_SAMPLER_DIM_BUF) {\n'
    '      half_dst = ir3_tex_query_half_dst(ctx, dst_type);\n'
    '      sam = emit_sam(ctx, OPC_GETSIZE, info,\n'
    '                     half_dst ? half_type(dst_type) : dst_type, 0b1111, lod,\n'
    '                     NULL);\n'
    '      if (half_dst)\n'
    '         sam->dsts[0]->flags |= IR3_REG_HALF;\n'
    '   } else {\n',
    'A850 getsize with a 16-bit destination',
)

replace(
    NIR,
    '   ir3_split_dest(b, dst, sam, 0, 4);\n'
    '\n'
    '   /* Array size actually ends up in .w rather than .z.',
    '   ir3_split_dest(b, dst, sam, 0, 4);\n'
    '   if (half_dst) {\n'
    '      for (unsigned i = 0; i < 4; i++)\n'
    '         dst[i] = ir3_COV(b, dst[i], half_type(dst_type), dst_type);\n'
    '   }\n'
    '\n'
    '   /* Array size actually ends up in .w rather than .z.',
    'A850 getsize conversion from 16 bits',
)
