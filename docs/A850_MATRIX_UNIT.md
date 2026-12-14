# Adreno 850 matrix unit (MALU) in Banners-AIO and the A8xx driver

The Adreno 850 has a matrix unit that multiplies whole blocks of numbers in one instruction. Qualcomm's
own driver offers it to apps as `VK_KHR_cooperative_matrix`; Mesa has no support for it on any Adreno
yet. Banners-AIO and the A8xx driver now drive it the same way the Qualcomm driver does, worked out from DriverLab
recordings of that driver on a REDMAGIC 12 Pro (December 2026).

What it is good for: GPU AI work (upscalers such as FSR 4 on the GPU, LLM inference through Vulkan,
image filters). Ordinary games do not use cooperative matrices, so they run as before.

## What the app sees

Only on the A850 (chip ID `0x44051431`): `VK_KHR_cooperative_matrix` with these configurations, all
subgroup scope, compute shaders only, subgroup size 64:

| M | N | K | A, B | C, result |
|---|---|---|---|---|
| 64 | 16, 32, 64 | 16 | f16 | f16 or f32 |
| 64 | 16, 32, 64 | 32 | u8 or s8 | s32, with or without saturation |

The hardware tile is 64 x 16; N = 32 and 64 are split into 16-column tiles by Mesa's
`nir_lower_cooperative_matrix_flexible_dimensions()`. The Qualcomm driver also lists fp32 (K = 8),
but it runs that on the normal ALU, not on the matrix unit, so it is left out.

## How the hardware is driven

### Instructions

Three new category-4 instructions and two category-7 ones (bit 63 first; all other bits as shown):

| Instruction | Encoding | Fields |
|---|---|---|
| `malu.lock` | `e6c0000000000000` | before the sequence |
| `malu.ldacc` (C registers to the accumulator) | opcode 16 | src reg bits 0-7, layout 8-15 (`0x02`), N code 46-47, acc type 48-51 (1 = 16-bit, 2 = 32-bit) |
| `malu.mma` (accumulator += A x B) | opcode 18 | A reg 0-7, A layout 8-15 (`0x02`), B reg 16-23, B layout 24-31 (`0x01`), saturate bit 42, (ss) bit 44, N code 46-47, type 48-51 (0 f16->f16, 1 f16->f32, 2 u8->s32, 3 s8->s32) |
| `malu.stacc` (accumulator to D registers) | opcode 17 | **dst reg bits 32-39**, layout 8-15 (`0x02`), (ss) bit 44, N code 46-47, acc type 48-51 |
| `malu.unlock` | `e6c8000000000000` | after the sequence |

Category-4 opcodes are bits 53-58; bits 40-41 are always `10`. `malu.mma` and `malu.stacc` carry
(ss) to wait for the matrix instruction before them; the first read of D needs (ss) as any SFU
result. Register groups need no alignment (the Qualcomm driver starts A at `r1.w`, for example).
A further category-7 instruction (`e658000000000000`) only appears in shaders with `coherent`
buffers and is not needed for the matrix unit. The layout codes `0x01` / `0x03` (column) and
N codes 1 / 2 (N = 32 / 64) are also used by the Qualcomm driver; Banners-AIO uses only the row
layout and N = 16.

### Lane layout (subgroup of 64 lanes, lane l)

- A (64 x K) and C / D (64 x N): lane l holds row l. f16 two to a 32-bit register, int8 four to one,
  low element first. A is always 8 registers, C / D 8 (f16) or 16 (32-bit) for N = 16.
- B (K x N): each row of B is spread over 64 / K lanes (4 for f16, 2 for int8). Lane l holds row
  l / (64 / K); its registers are the words j, j + 64 / K, ... of that row, with j = l % (64 / K).
  Two registers per lane for N = 16.

### GPU state

- **The submission must carry `KGSL_CMDBATCH_USES_MALU` (`0x00400000`)**, the name in Qualcomm's public kernel
  headers (github.com/qualcomm-linux/kgsl, `include/uapi/linux/msm_kgsl.h`). For such jobs the kernel adds
  `CP_POWER_CONTROL` "turn on mALU" before the job (`adreno_gen8_ringbuffer.c`); without it the unit stays
  powered off and the first matrix instruction, even `malu.lock`, waits forever (GPU hang). The kernel
  refuses the flag on GPUs without the unit. `KGSL_PROP_IS_MALU_ENABLED` (`0x38`) reports it on newer
  kernels; the REDMAGIC 12 Pro's kernel does not know the property (and the Qualcomm driver never asks), so
  Banners-AIO only turns the unit off on an explicit "no".
- Single 64-lane waves: `THREAD64` in `SP_CS_CNTL_0`, `SP_CS_WIE_CNTL_1` and `SP_CS_WGE_CNTL`
  (Turnip programs `THREAD128`, dual-wave dispatch, on A8xx otherwise).
- `SP_CS_CNTL_1` bit 9, `SP_CS_WGE_CNTL` bits 13-15, register `0xaaf5` = 8 (plain register write),
  `SP_CS_HYSTERESIS` = `0xd00`, register footprint at least 16: all as the Qualcomm driver.

## Speed (DriverLab speed test `matrix` / `matrix8`, REDMAGIC 12 Pro, GPU time, two runs)

| | Qualcomm driver | Banners-AIO |
|---|---|---|
| fp16 (TFLOPS) | 14.7 / 10.3 | 13.4 / 10.0 |
| int8 -> int32 (TOPS) | 21.3 / 14.9 | 19.5 / 18.3 |

The second runs are slower on both drivers (the phone was warmer). Row-major loads and stores move whole
32-bit words, as the Qualcomm driver does (VUID-RuntimeSpirv-OpCooperativeMatrixLoadKHR-08986 makes the rows
aligned); column-major ones still go element by element.

## Code

- `patches/one/malu/0001-tu-ir3-a850-matrix-unit-cooperative-matrix.patch`, applied by
  `patches/one/malu.py` as the last step of the AIO recipe and of the A8xx recipe (after `a850.py`).
- NIR: `cmat_muladd_ir3` intrinsic. ir3: `ir3_nir_lower_cooperative_matrix.c` (matrices become
  32-bit words per lane in the layout above), `OPC_MALU_MACRO` (A, B, C, D as register vectors),
  expanded after register allocation by `ir3_lower_malu()`, ISA definitions in
  `ir3-cat4.xml` / `ir3-cat7.xml`. Turnip: extension, properties, state, KGSL flag.
- Tools used for the mapping: DriverLab `tools/malu/` (branch `feat/matrix-cores`).
