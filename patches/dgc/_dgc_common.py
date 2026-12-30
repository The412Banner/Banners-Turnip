"""Shared helpers for patches/dgc/*.py (see patches/dgc/SOURCE).

Every script here is all-or-nothing: edits are made in memory, checked, and only then written.
When Mesa moved and an anchor no longer matches, the script prints a GitHub Actions warning and
leaves the tree untouched, so the driver still builds (without that fix) instead of failing.
"""
import sys
from pathlib import Path

OPTION = "tu_banners_dgc"
C_NAME = "banners_dgc"
DRIRC = Path("src/freedreno/vulkan/tu_drirc_gen.py")
CONF = Path("src/freedreno/vulkan/00-turnip-defaults.conf")

# Games that get the option (driconf, by executable and by VkApplicationInfo name).
GAMES = [
    ("CONTROL Resonant", "CONTROLResonant.exe"),
    ("Halo Infinite", "HaloInfinite.exe"),
]


def warn(name, msg):
    print(f"::warning title={name}::{msg} - this driver is built WITHOUT it", flush=True)
    print(f"{name}: SKIPPED: {msg}", file=sys.stderr, flush=True)
    sys.exit(0)


def need_mesa(name):
    if not Path("src/freedreno/vulkan/tu_device.cc").is_file():
        sys.exit(f"{name}: run from the Mesa tree")


def _regex(exe):
    out = []
    for ch in exe:
        if ch.isalpha():
            out.append(f"[{ch.upper()}{ch.lower()}]")
        elif ch == ".":
            out.append("[.]")
        else:
            out.append(ch)
    return "^" + "".join(out) + "$"


def option_edits():
    """(path, new text) pairs that declare the option and turn it on for GAMES; None if Mesa moved."""
    d = DRIRC.read_text()
    c = CONF.read_text()
    if f'B("{OPTION}"' not in d:
        anchor = "    misc_options = [\n"
        if d.count(anchor) != 1:
            return None
        d = d.replace(anchor, anchor +
                      f'        B("{OPTION}", False,\n'
                      '          "Banners-Turnip: VK_EXT_device_generated_commands (Mesa MR 46204) and A8xx command '
                      'stream storage reuse, for games that need them",\n'
                      f'          c_name="{C_NAME}"),\n\n', 1)
    if f'name="{OPTION}"' not in c:
        end = "    </device>\n</driconf>"
        if c.count(end) != 1:
            return None
        entries = ""
        for title, exe in GAMES:
            entries += (f'        <application name="{title}" executable="{exe}">\n'
                        f'            <option name="{OPTION}" value="true" />\n'
                        '        </application>\n'
                        f'        <application name="{title} (app name)" application_name_match="{_regex(exe)}">\n'
                        f'            <option name="{OPTION}" value="true" />\n'
                        '        </application>\n')
        c = c.replace(end, entries + end, 1)
    return [(DRIRC, d), (CONF, c)]


def write_all(edits):
    for path, text in edits:
        Path(path).write_text(text)
