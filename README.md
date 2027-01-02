<p align="center">
  <img src="logo.png" alt="Banners-Turnip" width="600"/>
</p>

# Banners-Turnip
[![Discord](https://img.shields.io/badge/Discord-Join%20Server-5865F2?logo=discord&logoColor=white)](https://discord.gg/n8S4G2WZQ4)


> Automated, bleeding-edge builds of the [Mesa Turnip](https://docs.mesa3d.org/drivers/freedreno.html) Vulkan driver, compiled directly from the latest upstream Mesa commits. Every release ships each driver three times: for [AdrenoTools](https://github.com/K11MCH1/AdrenoToolsDrivers)-compatible apps (X11), for Bannerlator Wayland containers, and as a glibc ICD for Bannerlator's Linux runtime and native Steam client.

[![Build Turnip (Combined)](https://github.com/The412Banner/Banners-Turnip/actions/workflows/turnip_build_combined.yml/badge.svg?branch=A8xx)](https://github.com/The412Banner/Banners-Turnip/actions/workflows/turnip_build_combined.yml)
[![Latest Release](https://img.shields.io/github/v/release/The412Banner/Banners-Turnip?label=latest%20release&color=blue)](https://github.com/The412Banner/Banners-Turnip/releases/latest)

---

## What Is This?

[Turnip](https://docs.mesa3d.org/drivers/freedreno.html) is the open-source Mesa Vulkan driver for Qualcomm Adreno GPUs — developed as part of the [Mesa](https://gitlab.freedesktop.org/mesa/mesa) project and maintained by the Freedreno community. Unlike the proprietary Qualcomm driver, Turnip is fully open-source and often ships fixes and feature support ahead of official Qualcomm releases.

This repo automatically builds Turnip from the absolute latest commit on `mesa/main` — no waiting for official Mesa releases. A [Mesa upstream watcher](.github/workflows/mesa-watcher.yml) polls for new commits every hour and triggers a fresh build automatically whenever `mesa/main` advances. Each driver comes as three ZIPs from the same Mesa commit and patches:

- an [AdrenoTools](https://github.com/K11MCH1/AdrenoToolsDrivers)-compatible ZIP you can drop straight into any compatible app (BannerHub/BCI, Winlator, Bannerlator X11, etc.);
- a **Wayland** ZIP for Bannerlator Wayland containers;
- a **Linux** ZIP for Bannerlator's Linux runtime — the gamescope session that runs Valve's native ARM64 Steam client.

The three differ in what they link against, which is what decides where each one can be loaded: the first two are **bionic** (Android) objects, the Linux one is **glibc**. A process can only load its own.

---

## Driver Variants & Downloads

Each release ships five drivers, each as three ZIPs built from the same Mesa commit and patches. Pick the driver for your GPU, then the ZIP for where you use it:

| Driver | GPUs | X11 / AdrenoTools ZIP | Bannerlator Wayland ZIP | Linux runtime ZIP |
| :--- | :--- | :--- | :--- | :--- |
| **Standard** | Adreno 6xx / 7xx (Snapdragon 8 Gen 3 and older) | `Turnip-<tag>.zip` | `Turnip-<tag>-Wayland.zip` | `Turnip-<tag>-Linux.zip` |
| **A8xx** (experimental) | Adreno 810 / 812 / 825 / 829 / 830 / 840 / 850 (Snapdragon 8 Elite series) | `Turnip-<tag>-A8xx.zip` | `Turnip-<tag>-A8xx-Wayland.zip` | `Turnip-<tag>-A8xx-Linux.zip` |
| **A710 / A720 / A722** (experimental) | Adreno 710 / 720 / 722 | `Turnip-<tag>-710-720-Test.zip` | `Turnip-<tag>-710-720-Test-Wayland.zip` | `Turnip-<tag>-710-720-Test-Linux.zip` |
| **8 Gen 2 One UI** | Adreno 740 (Snapdragon 8 Gen 2) whose UI glitches with Standard, e.g. Samsung One UI | `Turnip-<tag>-8G2-OneUI.zip` | `Turnip-<tag>-8G2-OneUI-Wayland.zip` | `Turnip-<tag>-8G2-OneUI-Linux.zip` |
| **Banners-AIO** (all SoC) | Every Adreno: 6xx, 7xx, 710 / 720 / 722, 8xx (including the Adreno 850) | `Turnip-<tag>-Banners-AIO.zip` | `Turnip-<tag>-Banners-AIO-Wayland.zip` | `Turnip-<tag>-Banners-AIO-Linux.zip` |

- **X11 / AdrenoTools ZIP:** BannerHub/BCI, Winlator, Bannerlator X11 containers and any other AdrenoTools app. This is also the driver that **puts the finished frame on the screen** on every path below — it is the only one with the Android surface WSI.
- **Wayland ZIP:** Bannerlator **Wayland containers** only. It's a Linux-style Vulkan driver (KGSL, Wayland, bionic) with Bannerlator's zero-copy patch, built by [`build_turnip_wayland.sh`](build_turnip_wayland.sh). It doesn't load as an AdrenoTools driver, and an X11 ZIP doesn't work as a Wayland game driver.
- **Linux runtime ZIP:** Bannerlator's **Linux runtime** — the gamescope session running Valve's native ARM64 Steam client. It's a **glibc** Vulkan ICD (KGSL, Wayland + X11 WSI) built by [`build_turnip_linux.sh`](build_turnip_linux.sh) against the same Arch Linux ARM packages that runtime is made of, plus the two KGSL fixes it needs ([`patches/linux/`](patches/linux)) and the fixes every ZIP carries ([`patches/common/`](patches/common)). It draws the Steam client's own UI (OpenGL → Zink → Vulkan) and every game the client launches (D3D → DXVK/VKD3D → Vulkan). The client and its games are glibc processes, so neither bionic ZIP can be loaded by them at all — and this one can't be loaded by an Android app or a Wine container. It ships the ICD and its manifest only; the libraries are the runtime's own.
- **Banners-AIO:** named like the other drivers so driver catalogs (DroidDeck, Nightlies) list it: `Turnip-v27.0.0-20261105-Banners-AIO.zip`, later builds that day `Turnip-v27.0.0-20261105-r2-Banners-AIO.zip`. In the emulator it shows as `Banners-AIO (all SoC) <tag>`.
- **BCn emulation: turn it off.** These drivers read the BCn-compressed textures PC games use directly on the GPU, so an app's *BCn emulation* setting only adds work. Turn it off in Winlator and other apps that have the setting. Bannerlator already turns it off by itself on every Adreno.
- CI checks every ZIP before it's attached. If a Wayland or Linux build fails, the release still ships its X11 ZIPs and the release notes say which ZIP is missing.

[**Download latest →**](https://github.com/The412Banner/Banners-Turnip/releases/latest) · [**Full build history →**](Mesa-commit-history.md)

### Fixes in every driver

Two bugs in Turnip's Adreno (KGSL) code were found here and carried as patches in every ZIP until Mesa fixed them. Both landed in Mesa `main` on 2026-10-08 in [MR 44838](https://gitlab.freedesktop.org/mesa/mesa/-/merge_requests/44838), so every driver built since has them from Mesa itself, and [`apply_common.sh`](patches/common/apply_common.sh) fails the build if a Mesa without them is ever used. Notes on both: [`patches/common/SOURCE`](patches/common/SOURCE). Max's WinNative series (mesh shaders, wave32, A8xx hang fixes) is [A8xx only](#a8xx--experimental).

| Fix (now in Mesa) | What was wrong | What it changes |
| :--- | :--- | :--- |
| *DirectX 12 no longer waits on the GPU every frame* ([e984ef29](https://gitlab.freedesktop.org/mesa/mesa/-/commit/e984ef29), credited to The412Banner) | A quick "has the GPU finished yet?" check was sent to the kernel as a wait with a zero time limit, and the Adreno kernel driver reads zero as "wait forever". VKD3D-Proton makes that check on every frame, so the CPU and GPU took turns instead of working at the same time. | The check now reads the GPU's last finished job and answers at once. On an Adreno 750, a DirectX 12 demo went from 378 to 1422 fps on X11 and from 588 to 3449 fps on Bannerlator's Wayland. [Full report](docs/KGSL_ZERO_TIMEOUT_POLL.md). |
| *No crash when a frame waits on two kinds of sync* ([1da50a1b](https://gitlab.freedesktop.org/mesa/mesa/-/commit/1da50a1b)) | When a submit waited on a GPU timestamp and a sync file together, the driver converted the wrong one and crashed. Cemu does that on every frame, so it crashed on its first frame. | The timestamp side is turned into the sync file and merged correctly. Proven with Cemu, RPCS3 and Dolphin in DroidDeck. |

One Mesa fix is applied here before Mesa merges it:

| Fix (Mesa MR, not merged yet) | What was wrong | What it changes |
| :--- | :--- | :--- |
| *Adreno 8xx VPC cache sizes* ([MR 46551](https://gitlab.freedesktop.org/mesa/mesa/-/merge_requests/46551), Artem Peshkov) | Mesa [`d6007622`](https://gitlab.freedesktop.org/mesa/mesa/-/commit/d60076223315ef8e75144e89a0177ad04ad850ab) (2026-11-19) moved the A8xx VPC cache sizes into three groups and two values came out wrong: `65 * 1024` instead of `64 * 1024` (large group: A830 / A831 / A840 / X2) and `48 * 102` instead of `48 * 1024` (medium group: A829). The MR reports a GPU hang in every app on an Adreno 840 from the first one. | [`mr46551_vpc_typos.py`](patches/common/mr46551_vpc_typos.py) corrects both in every driver; once Mesa has the MR it only checks the values. |

Three game fixes are added here and are not in Mesa yet:

| Fix (this repo) | What was wrong | What it changes |
| :--- | :--- | :--- |
| *F1 2020 starts* ([script](patches/common/barrier_waves_late.py)) | The driver asks whether all waves of a compute shader with a barrier fit the chip, and ends the program if not. It asked during register allocation, when every break of an unrolled loop still counts as a place on the branch stack: 34 for one shader of F1 2020, where 32 fit. Finished, the shader needs 4. Adreno 740, 750 and 830 all refused it. | The question is asked when the count is final. F1 2020 runs on an Adreno 830; a compute test of the same kind gives only right numbers on an Adreno 830 and 750, where the driver ended it before. |
| *MIO: Memories in Orbit draws its whole level on Adreno 7xx* (since 22ed1e9e) | MIO reads its 650 MB level geometry through storage buffers of 512 MiB and 138 MiB. Turnip caps a storage buffer at 128 MiB on A7xx, so most of the level read back as empty: no floor, flat fog-coloured slabs. A8xx allows 2 GiB, so only 8 Elite devices worked. | Every driver turns on Mesa's `tu_enable_ssbo_emulation` for `mio.exe`. Proven on an Adreno 750 with the same save (on, off, and forced off). With other Turnip builds from after 2026-06-10, set `tu_enable_ssbo_emulation=true` yourself. [Full report](docs/MIO_A7XX_SSBO_LIMIT.md). |
| *UNCHARTED: Legacy of Thieves Collection on Adreno 7xx* | The game needs `tu_enable_ssbo_emulation` on A7xx (user report on an Adreno 750: the same driver with the variable set by hand fixed it). | Every driver turns on `tu_enable_ssbo_emulation` for `u4.exe`, `tll.exe`, `u4-l.exe` and `tll-l.exe`. With other Turnip builds from after 2026-06-10, set `tu_enable_ssbo_emulation=true` yourself. |

Wayland ZIPs were missing from v27.0.0-20261101-r5 through v27.0.0-20261103-r4 after a Mesa header change; fixed in 80fd599c ([details](docs/WAYLAND_ANDROID_GUARD.md)).

### A6xx / A7xx — Standard

Mesa `main` (which now carries [both fixes found here](#fixes-in-every-driver)), with no GPU-specific patches. No mesh shaders or wave32: on A7xx those can steer DirectX 12 games onto slower emulated paths, so they stay on the A8xx driver. Compatible with Adreno 600–700 series GPUs (Snapdragon 600–800 series, including 7 Gen and 8 Gen 1–3).

### 8 Gen 2 One UI

Standard plus [`8g2_oneui.py`](patches/8g2_oneui.py), which turns on `enable_tp_ubwc_flag_hint` for the Adreno 740. That setting has to match between every driver on the device, or scaled copies come out corrupted. Mesa leaves it off to match the older system driver most 8 Gen 2 devices ship. Newer firmware such as recent Samsung One UI turns it on, so with the Standard driver the phone's UI glitches or flickers. Use this driver only if you see that; on other 8 Gen 2 devices it causes the same glitch. To try it without changing driver, set `FD_DEV_FEATURES=enable_tp_ubwc_flag_hint=1` (Bannerlator has this as a checkbox in the container's graphics driver settings). Other GPUs are unaffected.

### A710 / A720 / A722 — Experimental / Work in Progress

Injects hardware-specific GPU entries and magic registers for Adreno 710, 720, and 722 on top of Mesa `main` via [`a710-720.py`](patches/a710-720.py) — based on community research by [Vauzi-17](https://github.com/Vauzi-17/710). No upstream Mesa support exists for these GPUs yet. Early results are promising. Recommended: force sysmem mode via `TU_DEBUG=sysmem` until GMEM is confirmed stable. Winlator users: set `WRAPPER_BLIT=1`.

### A8xx — Experimental

Targets Adreno 800-series (Snapdragon 8 Elite series — A810, A812, A825, A829, A830, A840, A850). Built from Mesa `main` (which now carries [both fixes found here](#fixes-in-every-driver)) and the following on top (the same for the X11, Wayland and Linux ZIPs). Max's WinNative series ([`patches/a8xx-winnative/`](patches/a8xx-winnative), from [WinNative-Emu/Drivers](https://github.com/WinNative-Emu/Drivers)) is applied by `apply_common.sh` for this driver only:

| Patch | What it does |
| :--- | :--- |
| [`a8xx_gen8.patch`](patches/a8xx_gen8.patch) | 11 commits from whitebelyash's [`turnip/gen8`](https://github.com/whitebelyash/mesa-unified) stack (as shipped in tu_v29 / StevenMXZ v33): A8xx GPU configs, UBWC gralloc detection, `disable_gmem` GPU property, Steam Deck spoof (`TU_DEBUG=deck_emu`), A810 fixes. Rebased 2026-11-20 onto Mesa's VPC cache groups ([`d6007622`](https://gitlab.freedesktop.org/mesa/mesa/-/commit/d60076223315ef8e75144e89a0177ad04ad850ab)): the A810 / A812 / A825 / A829 entries take their VPC cache sizes from Mesa's groups (small / large / medium) instead of the per-GPU values the stack set; every other value is the stack's |
| [`a825_entry.py`](patches/a825_entry.py) | The Adreno 825 entry (whitebelyash's "enable A825" with DVD's cache settings and offsets, until 2026-11-26 part of the patch above). Added only while Mesa has no A825; once Mesa has its own ([MR 46716](https://gitlab.freedesktop.org/mesa/mesa/-/merge_requests/46716)) the driver uses Mesa's, and the build does not clash with it |
| [`a850.py`](patches/a850.py) | The Adreno 850 (chip ID `0x44051431`, shared with Banners-AIO): its own device entry (the 3-slice A840 entry with the register values the Qualcomm driver writes on the A850), draw index / base vertex / base instance from vertex-shader input registers as the Qualcomm driver does, no category-4 repeat (*misakayuuki*), and the Droid-Deck/Drivers A850 shader fixes (*DeadmanDog*, Droid-Deck/Drivers#42; *maxjivi05*, Droid-Deck/Drivers#49). Tested on a REDMAGIC 12 Pro. |
| [`a8xx_shared_mem.py`](patches/a8xx_shared_mem.py) | `cs_shared_mem_size` 32 KiB → 64 KiB on every device entry |
| [`a8xx_no_double_threadsize.py`](patches/a8xx_no_double_threadsize.py) | Keeps Mesa's `supports_double_threadsize = False` for A8xx. The gen8 stack's "update a8xx family configs" commit turns it on, and subgroup math in compute shaders then gives wrong results on an Adreno 830 (660 of 660 conformance tests); with Mesa's value they pass and speed is unchanged. Found 2026-11-05 by leaving each gen8 commit out in turn ([report](docs/A8XX_DOUBLE_THREADSIZE.md)). |
| [`a8xx-winnative/0001`](patches/a8xx-winnative/0001-tu-Emulate-VK_EXT_mesh_shader-with-compute.patch), [`0002`](patches/a8xx-winnative/0002-tu-ir3-Support-a-required-subgroup-size-of-half-a-wa.patch) — *DirectX 12 Ultimate: mesh shaders + wave32* | Turnip has no `VK_EXT_mesh_shader`, so VKD3D-Proton can't offer DX12 mesh shaders, and it rejects `WaveSize(32)` shaders on A8xx's 64-wide waves. Games that need them (FINAL FANTASY VII REBIRTH, Alan Wake 2) render wrong or not at all. Task and mesh shaders run as compute into a ring that a generated vertex shader draws; render passes with mesh draws use sysmem. (Upstream it would also switch on for A7xx; this repo builds it into the A8xx driver only.) A required subgroup size of 32 works on A8xx (each half-wave is a subgroup). From Max (MaxsTechReview) in [WinNative-Emu/Drivers](https://github.com/WinNative-Emu/Drivers). |
| [`a8xx-winnative/0003`](patches/a8xx-winnative/0003-ir3-Sanitize-cube-map-directions-on-A8XX.patch), [`0004`](patches/a8xx-winnative/0004-tu-Invalidate-bindless-descriptors-through-the-A8XX-.patch), [`0005`](patches/a8xx-winnative/0005-tu-kgsl-Fetch-A8XX-command-streams-through-a-virtual.patch) — *A8xx GPU hangs* | Three Adreno 8xx hangs found in FINAL FANTASY VII REBIRTH: a cube-map lookup with an empty direction, stale bindless descriptors, and freeing command memory. Each fix only takes effect on Adreno 8xx; older GPUs are unchanged. Max's IB cache (0006) is left out: it broke the Linux driver on some Adreno 840s. From Max, as above. |
| [`a8xx-dd/0006`](patches/a8xx-dd/0006-ir3-shuffle-broadcast.patch) — *from DroidDeck's Turnip* | A fix from [Droid-Deck/Drivers](https://github.com/Droid-Deck/Drivers) (Nikolay Nadorichev, maxjivi05): subgroup shuffles with a broadcast index no longer loop once per invocation. Their second fix (descriptor sets stay aligned after `vkResetDescriptorPool`, invisible UI in Detroit: Become Human) was dropped on 2026-11-20 because Mesa fixes the same bug since [`cd38201`](https://gitlab.freedesktop.org/mesa/mesa/-/commit/cd38201df6d9139ceeeb02e2fd0edd873de4ea10) (Danylo Piliaiev, MR 46498), so every driver has it. See [SOURCE](patches/a8xx-dd/SOURCE). |

Tips: `TU_DEBUG=sysmem` if an A830 looks glitchy; `TU_DEBUG=deck_emu` if a game won't start. **Use at your own risk.**

### Banners-AIO — one driver for every Adreno

The A8xx recipe above plus the A722 entry, in one driver that runs on every Adreno GPU. [`one_gpu_gates.py`](patches/one/one_gpu_gates.py) keeps the A8xx-wide changes on A8xx chips only, so every other GPU behaves like its own driver here, and compute shared memory stays 32 KiB on every GPU. [`one_fixes.py`](patches/one/one_fixes.py) adds fixes that each reach only the GPUs they are for; several come unchanged from [Droid-Deck/Drivers](https://github.com/Droid-Deck/Drivers), with their authors listed in [`patches/one/dd/SOURCE.md`](patches/one/dd/SOURCE.md). The recipe was tested on an Adreno 830, 750 and 722 before it joined the hourly builds.

---

## Workflows

| Workflow | Trigger | What it builds |
| :--- | :--- | :--- |
| **Build Turnip (Combined)** | Auto (mesa-watcher) or manual | Standard + A8xx + A710/A720/A722 + 8 Gen 2 One UI + Banners-AIO, Android, Wayland and Linux builds in parallel from one Mesa commit; each ZIP is checked in CI, then published as a single tagged release with notes written from what built (manual runs can set `dry_run` to build and verify without publishing) |
| **Build Turnip A8xx (Experimental)** | Manual | Standalone A8xx test build — faster iteration outside the release cycle |
| **Build Turnip (Perf 6xx/7xx)** | Manual | A6xx/A7xx only, compiled with `-O3` + ThinLTO for performance testing |

---

## Installation

- **BannerHub / BCI:** Component Manager → Add New Component → select the X11 / AdrenoTools ZIP
- **AdrenoTools-compatible apps (Winlator, Bannerlator X11, etc.):** load the X11 / AdrenoTools ZIP in GPU driver settings
- **Bannerlator Wayland containers:** *Import Wayland game driver (.zip)* → select the `-Wayland.zip`, then pick it as the container's Wayland game driver
- **Bannerlator Linux runtime (native Steam client):** import the `-Linux.zip` as the Linux shortcut's driver; it replaces the runtime's own `usr/lib/libvulkan_freedreno.so`

---

## Latest Build

<!-- LATEST_BUILD_START -->
| | |
| :--- | :--- |
| **Mesa version** | 27.0.0 |
| **Vulkan version** | Vulkan 1.4.370 |
| **Commit** | [`77df343`](https://gitlab.freedesktop.org/mesa/mesa/-/commit/77df343f3ba82fcf36f9651a8eae4f40e43b6a2d) |
| **Commit date** | 2027-01-02 |
| **Commit title** | radeonsi: free the binary of a shader part that failed to compile |
| **Build date** | 20270102 |
| **Downloads** | X11 / AdrenoTools: 5 ZIPs · Bannerlator Wayland: 5 ZIPs · Linux runtime: 5 ZIPs |
| **Release** | [v27.0.0-20270102-r4](https://github.com/The412Banner/Banners-Turnip/releases/tag/v27.0.0-20270102-r4) |
<!-- LATEST_BUILD_END -->

---

## Recent Builds (Last 24 Hours)

<!-- RECENT_BUILDS_START -->
| Tag | Date | Commit | Description | Vulkan |
| :--- | :--- | :--- | :--- | :--- |
| [v27.0.0-20270102-r4](https://github.com/The412Banner/Banners-Turnip/releases/tag/v27.0.0-20270102-r4) | 2027-01-02 | [`77df343`](https://gitlab.freedesktop.org/mesa/mesa/-/commit/77df343f3ba82fcf36f9651a8eae4f40e43b6a2d) | radeonsi: free the binary of a shader part that failed to compile | Vulkan 1.4.370 |
| [v27.0.0-20270102-r3](https://github.com/The412Banner/Banners-Turnip/releases/tag/v27.0.0-20270102-r3) | 2027-01-02 | [`0a72b89`](https://gitlab.freedesktop.org/mesa/mesa/-/commit/0a72b89a4fdcd5b4f70ecc698ba5651e66745d6a) | util/u_cpu_detect: store L3_affinity_masks in static .bss storage | Vulkan 1.4.370 |
| [v27.0.0-20270102](https://github.com/The412Banner/Banners-Turnip/releases/tag/v27.0.0-20270102) | 2027-01-02 | [`ddc46a8`](https://gitlab.freedesktop.org/mesa/mesa/-/commit/ddc46a8b423fd2f2ebbbf5d09cabe2009db317e1) | gallium: fix integer overflow in util_resource_copy_region | Vulkan 1.4.370 |
| [v27.0.0-20270101-r4](https://github.com/The412Banner/Banners-Turnip/releases/tag/v27.0.0-20270101-r4) | 2027-01-01 | [`156afc3`](https://gitlab.freedesktop.org/mesa/mesa/-/commit/156afc3340ca7faa0095f5b5394da19e277cf9aa) | rusticl: clamp printf buffer length | Vulkan 1.4.370 |
| [v27.0.0-20270101-r2](https://github.com/The412Banner/Banners-Turnip/releases/tag/v27.0.0-20270101-r2) | 2027-01-01 | [`d302416`](https://gitlab.freedesktop.org/mesa/mesa/-/commit/d30241669c54e56c78c8981bd147c438da8938f0) | nir/opt_algebraic: create shfr with ishr+bitfield_select | Vulkan 1.4.370 |
<!-- RECENT_BUILDS_END -->

---

## Release Tags

Tags follow the format `v{mesa-version}-{YYYYMMDD}`:

| Tag | Meaning |
| :--- | :--- |
| `v26.2.0-20260427` | First build of the day |
| `v26.2.0-20260427-r2` | Second build of the same day |
| `v26.2.0-20260427-r3` | Third build of the same day |

The `-r` counter starts fresh each day. Multiple builds on the same day happen when Mesa receives more than one commit within 24 hours — each new upstream commit triggers a new build.

---

## Forking / Self-Hosting

You can fork this repo and get fully automated builds running with minimal setup — no custom secrets or external accounts required. All CI uses the built-in `GITHUB_TOKEN`.

**After forking:**

1. **Enable Actions** — GitHub disables Actions on forks by default. Go to **Settings → Actions → General** and set it to *Allow all actions*.

2. **Enable write permissions for Actions** — Under **Settings → Actions → General → Workflow permissions**, select *Read and write permissions*. This is required for the watcher to commit hash files, update the README, and trigger builds.

3. **Reset state files** — The repo ships with state files that track upstream positions. Reset them so your fork starts clean:
   - `mesa_hash.txt` — clear or delete (watcher records the current Mesa HEAD here; a stale value skips the first build trigger)
   - `steven_last_tag.txt` — clear or delete (same, for the StevenMXZ release watcher)
   - `perf_build_number.txt` — set to `1` (incremented and committed by the perf build workflow; leaving it at the current value just means your first perf build gets a higher number, which is harmless but confusing)

4. **Keep the branch named `A8xx`** — The README auto-update step in `turnip_build_combined.yml` has `A8xx` hardcoded in four places (`git fetch/checkout/pull/push origin A8xx`). If you rename the branch, that step will fail and your README won't auto-update. Either keep the branch as `A8xx` or do a find-and-replace in `.github/workflows/turnip_build_combined.yml` to match your branch name.

5. **Update cosmetic repo references** *(optional)* — A few strings in the workflows reference the original repo: patch links in release note bodies and `"author"` in `meta.json`. Search for `The412Banner` in `.github/` and in `build_turnip*.sh`, and update to your own username/repo if desired. These don't affect build functionality.

6. **Kick off your first build** — GitHub Actions schedules don't fire automatically on forks until the repo sees some activity. Manually trigger either:
   - **Mesa Upstream Watcher** → *Run workflow* — records the current Mesa HEAD and fires a combined build if it's new
   - **Build Turnip (Combined)** → *Run workflow* — builds and publishes a release immediately without waiting for the watcher

Once those steps are done, the watcher polls Mesa upstream every hour and triggers a fresh build automatically — no further maintenance needed.

---

## Credits

This project wouldn't exist without the hard work and dedication of these community members. A huge thank you to each of them for sharing their knowledge, publishing their work openly, and being available to help — they're the reason any of this is possible.

| | |
| :--- | :--- |
| [**Mesa / Freedreno**](https://gitlab.freedesktop.org/mesa/mesa) | The open-source project that Turnip is part of — without Mesa and the Freedreno community's ongoing development, none of this exists. |
| [**whitebelyash**](https://github.com/whitebelyash) | Author of the [mesa-tu8](https://github.com/whitebelyash/mesa-tu8) A8xx patchset — the foundation of our A8xx driver variant. His research into A810/A825/A829/A830 GPU enablement, KGSL support, and UBWC fixes made Snapdragon 8 Elite Turnip support possible. |
| [**Vauzi**](https://github.com/Vauzi-17) | Author of the [A710/A720/A722 GPU enablement work](https://github.com/Vauzi-17/710) — hardware-specific magic registers, tuned GPU properties, and chip ID research that our experimental 710/720/722 test build is built on. |
| [**bylaws**](https://github.com/bylaws) | Creator of [libadrenotools](https://github.com/bylaws/libadrenotools) — the driver loading framework that makes all of this usable on Android without root. Without libadrenotools, custom Turnip builds would have no delivery mechanism. |
| [**Kimchi**](https://github.com/K11MCH1) | Maintainer of [AdrenoToolsDrivers](https://github.com/K11MCH1/AdrenoToolsDrivers) — one of the most well-established and trusted custom driver repositories in the Android GPU community, built on top of libadrenotools. |
| [**Droid-Deck/Drivers**](https://github.com/Droid-Deck/Drivers) | Fixes used unchanged in Banners-AIO, with permission: K11MCH1 (render-pass flush, 32-bit SSBO offset wrap), Charles DuBose (process memory budget), Leb-Sun (IMapper5 gralloc, UBWC swapchain), Gustash (A8xx LRZ reset), airidosas252 (A8xx 1 GiB buffers), misakayuuki (A845/A850 category-4 repeat). Details in [`patches/one/dd/SOURCE.md`](patches/one/dd/SOURCE.md). |
| [**StevenMXZ**](https://github.com/StevenMXZ) | For his ongoing Turnip builds and releases that the community relies on, and for making his work openly available for others to build upon. |

Also thanks to anyone I forgot and not listed — the Android GPU community is full of people whose contributions quietly make things work, and they deserve recognition too.

---

<sub>☕ [Support on Ko-fi](https://ko-fi.com/the412banner)</sub>


## Community

Join our Discord: https://discord.gg/n8S4G2WZQ4
