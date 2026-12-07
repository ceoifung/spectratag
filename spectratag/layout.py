"""Shared geometry for SpectraTag markers.

A marker is a 12 by 12 module square sitting inside a white quiet zone:

    ring 0          black frame, used to find the square
    ring 1          white guard, plus 4 beacons and 8 color ticks
    rows/cols 2..9  8 by 8 black/white core

The core is sixteen 2 by 2 blocks. Fifteen blocks hold Reed–Solomon
symbols. The bottom-right block is a fixed calibration checker so the
decoder can tell a real grid from a random quad.

Nothing in this file is secret. The private part is the seed, which
decides how symbols are scrambled into those fifteen blocks and how
the color ticks map back to bits.
"""

from __future__ import annotations

GRID = 12
CORE_ORIGIN = 2
CORE_SIZE = 8
BLOCKS_PER_SIDE = 4
N_BLOCKS = 16
CALIBRATION_BLOCK = 15
N_SYMBOLS = 15
N_DATA_SYMBOLS = 6  # 16-bit payload + one CRC-8 byte, as nibbles
RS_PARITY = N_SYMBOLS - N_DATA_SYMBOLS  # 9
RS_MAX_ERRORS = RS_PARITY // 2  # 4 symbol errors

PAYLOAD_MIN = 0
PAYLOAD_MAX = 65535

FORMAT_ID = "spectratag-v1"

# Dark = 1, light = 0. A checker survives a uniform smear better than a solid block.
CALIBRATION_BITS = (1, 0, 0, 1)

# Canonical orientation, after the marker has been rotated upright.
# These four hues are not used as data colors.
BEACON_AT = {
    (1, 1): "green",
    (1, GRID - 2): "yellow",
    (GRID - 2, 1): "cyan",
    (GRID - 2, GRID - 2): "magenta",
}

# Clockwise from the top edge. Each tick stores two MAC bits.
TICK_AT = (
    (1, 4),
    (1, 7),
    (4, GRID - 2),
    (7, GRID - 2),
    (GRID - 2, 7),
    (GRID - 2, 4),
    (7, 1),
    (4, 1),
)

# Dibit 0..3 before the seed permutes them.
TICK_PALETTE = ("red", "green", "blue", "yellow")

# OpenCV BGR. Chromatic entries are saturated on purpose so a nearest-hue
# classifier still lands on the right name after mild white-balance shift.
BGR = {
    "white": (255, 255, 255),
    "black": (18, 18, 18),
    "red": (24, 24, 220),
    "green": (24, 170, 24),
    "blue": (220, 40, 24),
    "yellow": (24, 210, 230),
    "cyan": (220, 200, 24),
    "magenta": (200, 24, 190),
}


def block_origin(block: int) -> tuple[int, int]:
    """Top-left module of a core block, in marker coordinates."""
    br, bc = divmod(block, BLOCKS_PER_SIDE)
    return CORE_ORIGIN + br * 2, CORE_ORIGIN + bc * 2


def iter_cells_at_depth(depth: int):
    for r in range(GRID):
        for c in range(GRID):
            if min(r, c, GRID - 1 - r, GRID - 1 - c) == depth:
                yield r, c


def iter_border_cells():
    return iter_cells_at_depth(0)


def iter_ring_cells():
    return iter_cells_at_depth(1)


def iter_white_ring_cells():
    reserved = set(BEACON_AT) | set(TICK_AT)
    for rc in iter_ring_cells():
        if rc not in reserved:
            yield rc


def iter_core_cells():
    for r in range(CORE_ORIGIN, CORE_ORIGIN + CORE_SIZE):
        for c in range(CORE_ORIGIN, CORE_ORIGIN + CORE_SIZE):
            yield r, c


def _validate() -> None:
    ticks = list(TICK_AT)
    if len(ticks) != len(set(ticks)):
        raise RuntimeError("duplicate color ticks")
    if set(ticks) & set(BEACON_AT):
        raise RuntimeError("a tick overlaps a beacon")
    for r, c in list(ticks) + list(BEACON_AT):
        if min(r, c, GRID - 1 - r, GRID - 1 - c) != 1:
            raise RuntimeError(f"marker {(r, c)} is not on the guard ring")
    if len(list(iter_border_cells())) != GRID * 4 - 4:
        raise RuntimeError("unexpected border size")
    if len(list(iter_core_cells())) != N_BLOCKS * 4:
        raise RuntimeError("core does not match the block grid")
    seen = set()
    for block in range(N_BLOCKS):
        r0, c0 = block_origin(block)
        for dr in range(2):
            for dc in range(2):
                seen.add((r0 + dr, c0 + dc))
    if seen != set(iter_core_cells()):
        raise RuntimeError("blocks do not tile the core")


_validate()
