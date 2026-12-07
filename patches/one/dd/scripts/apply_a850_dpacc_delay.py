from mesa_edit import replace

replace(
    'src/freedreno/ir3/ir3_delay.c',
    '   bool slow_mova = compiler->dev_id->chip_id == UINT64_C(0x44051431) &&\n'
    '                    (writes_addr0(consumer) || writes_addr1(consumer));\n'
    '\n'
    '   /* assigner must be alu: */\n'
    '   if (is_flow(consumer) || is_sfu(consumer) || is_tex(consumer) ||\n'
    '       is_mem(consumer) || slow_mova) {\n',
    '   bool slow_mova = compiler->dev_id->chip_id == UINT64_C(0x44051431) &&\n'
    '                    (writes_addr0(consumer) || writes_addr1(consumer));\n'
    '   bool slow_dpacc = compiler->dev_id->chip_id == UINT64_C(0x44051431) &&\n'
    '                     (assigner->opc == OPC_DP2ACC ||\n'
    '                      assigner->opc == OPC_DP4ACC);\n'
    '\n'
    '   /* assigner must be alu: */\n'
    '   if (is_flow(consumer) || is_sfu(consumer) || is_tex(consumer) ||\n'
    '       is_mem(consumer) || slow_mova || slow_dpacc) {\n',
    'A850 non-ALU delay after dp2acc / dp4acc (scheduling)',
)

replace(
    'src/freedreno/ir3/ir3_legalize.c',
    '                  delay = (consumer_alu && matching_size)\n'
    '                             ? compiler->delay_slots.alu_to_alu\n'
    '                             : compiler->delay_slots.non_alu;\n',
    '                  bool slow_dpacc =\n'
    '                     compiler->dev_id->chip_id == UINT64_C(0x44051431) &&\n'
    '                     (instr->opc == OPC_DP2ACC || instr->opc == OPC_DP4ACC);\n'
    '\n'
    '                  delay = (consumer_alu && matching_size && !slow_dpacc)\n'
    '                             ? compiler->delay_slots.alu_to_alu\n'
    '                             : compiler->delay_slots.non_alu;\n',
    'A850 non-ALU delay after dp2acc / dp4acc (legalize)',
)
