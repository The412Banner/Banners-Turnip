from mesa_edit import replace

replace(
    'src/freedreno/ir3/ir3_delay.c',
    '   /* assigner must be alu: */\n'
    '   if (is_flow(consumer) || is_sfu(consumer) || is_tex(consumer) ||\n'
    '       is_mem(consumer)) {\n',
    '   bool slow_mova = compiler->dev_id->chip_id == UINT64_C(0x44051431) &&\n'
    '                    (writes_addr0(consumer) || writes_addr1(consumer));\n'
    '\n'
    '   /* assigner must be alu: */\n'
    '   if (is_flow(consumer) || is_sfu(consumer) || is_tex(consumer) ||\n'
    '       is_mem(consumer) || slow_mova) {\n',
    'A850 non-ALU delay before an address register write (scheduling)',
)

LEGALIZE = 'src/freedreno/ir3/ir3_legalize.c'

replace(
    LEGALIZE,
    '   unsigned delay = 0;\n'
    '   foreach_src_n (src, n, instr) {\n'
    '      if (src->flags & (IR3_REG_CONST | IR3_REG_IMMED | IR3_REG_SHARED))\n'
    '         continue;\n',
    '   bool slow_mova = compiler->dev_id->chip_id == UINT64_C(0x44051431) &&\n'
    '                    (writes_addr0(instr) || writes_addr1(instr));\n'
    '   bool consumer_alu = is_alu(instr) && !slow_mova;\n'
    '\n'
    '   unsigned delay = 0;\n'
    '   foreach_src_n (src, n, instr) {\n'
    '      if (src->flags & (IR3_REG_CONST | IR3_REG_IMMED | IR3_REG_SHARED))\n'
    '         continue;\n',
    'A850 address register writes as non-ALU consumers',
)

replace(
    LEGALIZE,
    '            *get_ready_slot(state, src, num, is_alu(instr), true);\n',
    '            *get_ready_slot(state, src, num, consumer_alu, true);\n',
    'A850 non-ALU delay before an address register write (legalize)',
)
