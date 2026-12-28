#!/usr/bin/env python3
"""
Adreno 850: rgetpos (position of a sample) writes a 16-bit result.

The A850 ignores the (f32) type of rgetpos: the two components always go to half registers with
the destination's number. ir3 asked for full registers, so
  - the position was never written (interpolateAtSample / gl_SamplePosition read whatever was in
    the register), and
  - half register hrN overlaps full register r(N/2): rgetpos r31.z overwrote r15.w.
Seen in Control (macOS version, 4x MSAA): skin and clothes black, because r15.w held the texture
index of the fog volume. Measured on a Red Magic 12 Pro (chip ID 0x44051431) on 2026-12-28: with
a half destination all four positions of 4x MSAA are exact and no other register changes.

Same family as DD-Turnip's scripts/apply_a850_tex_query_half.py (getlod, getsize, ...).
Run from the Mesa tree.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "dd" / "scripts"))
from mesa_edit import replace  # noqa: E402

replace(
    "src/freedreno/ir3/ir3_compiler_nir.c",
    "      } else {\n"
    "         offset->cat5.type = TYPE_F32;\n"
    "         offset->dsts[0]->wrmask = 0x3;\n"
    "         ir3_split_dest(b, dst, offset, 0, 2);\n"
    "      }\n",
    "      } else if (ctx->compiler->dev_id->chip_id == UINT64_C(0x44051431)) {\n"
    "         /* A850: rgetpos writes half registers whatever its type is. */\n"
    "         offset->cat5.type = TYPE_F16;\n"
    "         offset->dsts[0]->flags |= IR3_REG_HALF;\n"
    "         offset->dsts[0]->wrmask = 0x3;\n"
    "         struct ir3_instruction *hpos[2];\n"
    "         ir3_split_dest(b, hpos, offset, 0, 2);\n"
    "         dst[0] = ir3_COV(b, hpos[0], TYPE_F16, TYPE_F32);\n"
    "         dst[1] = ir3_COV(b, hpos[1], TYPE_F16, TYPE_F32);\n"
    "      } else {\n"
    "         offset->cat5.type = TYPE_F32;\n"
    "         offset->dsts[0]->wrmask = 0x3;\n"
    "         ir3_split_dest(b, dst, offset, 0, 2);\n"
    "      }\n",
    "A850 rgetpos with a 16-bit destination",
)
