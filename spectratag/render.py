"""Draw SpectraTag markers and organizer sheets."""

from __future__ import annotations

import math

import cv2
import numpy as np

from spectratag.codec import build_modules, check_payload, check_seed
from spectratag.layout import (
    BEACON_AT,
    BGR,
    CALIBRATION_BLOCK,
    GRID,
    TICK_AT,
    block_origin,
)


def generate_marker(
    payload: int,
    seed: str,
    module_px: int = 32,
    quiet_modules: int = 1,
) -> np.ndarray:
    """Return a BGR image of one marker, including the white quiet zone.

    The quiet zone is part of the printed sticker. Leave it intact when
    cutting, otherwise the black frame merges with a dark background and
    the finder has nothing to lock onto.
    """
    if isinstance(module_px, bool) or not isinstance(module_px, int) or module_px < 4:
        raise ValueError("module_px must be an int >= 4")
    if isinstance(quiet_modules, bool) or not isinstance(quiet_modules, int) or quiet_modules < 0:
        raise ValueError("quiet_modules must be an int >= 0")
    modules = build_modules(payload, seed)
    return paint_modules(modules, module_px, quiet_modules)


def paint_modules(modules: list[list[str]], module_px: int, quiet_modules: int) -> np.ndarray:
    span = GRID + 2 * quiet_modules
    canvas = np.empty((span * module_px, span * module_px, 3), np.uint8)
    canvas[:] = BGR["white"]
    for r in range(GRID):
        for c in range(GRID):
            y = (quiet_modules + r) * module_px
            x = (quiet_modules + c) * module_px
            canvas[y : y + module_px, x : x + module_px] = BGR[modules[r][c]]
    return canvas


def render_sheet(
    payloads: list[int],
    seed: str,
    module_px: int = 28,
    columns: int = 3,
    labels: bool = False,
    quiet_modules: int = 1,
) -> np.ndarray:
    """A page of markers. Labels print the payload; leave them off for field sheets."""
    check_seed(seed)
    if not payloads:
        raise ValueError("payloads is empty")
    for payload in payloads:
        check_payload(payload)
    if columns < 1:
        raise ValueError("columns must be >= 1")
    sample = generate_marker(payloads[0], seed, module_px, quiet_modules)
    marker_h, marker_w = sample.shape[:2]
    label_h = 42 if labels else 0
    pad = max(12, module_px // 2)
    rows = math.ceil(len(payloads) / columns)
    width = columns * marker_w + (columns + 1) * pad
    height = rows * (marker_h + label_h) + (rows + 1) * pad
    sheet = np.full((height, width, 3), 242, np.uint8)
    for index, payload in enumerate(payloads):
        marker = sample if index == 0 else generate_marker(payload, seed, module_px, quiet_modules)
        row, col = divmod(index, columns)
        x = pad + col * (marker_w + pad)
        y = pad + row * (marker_h + label_h + pad)
        sheet[y : y + marker_h, x : x + marker_w] = marker
        if labels:
            cv2.putText(
                sheet,
                f"ID {payload}",
                (x, y + marker_h + 28),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (20, 20, 20),
                2,
                cv2.LINE_AA,
            )
    return sheet


def render_layout_guide(module_px: int = 36) -> np.ndarray:
    """A labeled picture of the regions. This image is not a valid marker."""
    span = GRID
    marker = np.empty((span * module_px, span * module_px, 3), np.uint8)
    marker[:] = (230, 230, 230)
    region = [["guard" for _ in range(GRID)] for _ in range(GRID)]
    for r in range(GRID):
        for c in range(GRID):
            if min(r, c, GRID - 1 - r, GRID - 1 - c) == 0:
                region[r][c] = "frame"
    for block in range(16):
        r0, c0 = block_origin(block)
        name = "calibration" if block == CALIBRATION_BLOCK else "data"
        for dr in range(2):
            for dc in range(2):
                region[r0 + dr][c0 + dc] = name
    for rc in BEACON_AT:
        region[rc[0]][rc[1]] = "beacon"
    for rc in TICK_AT:
        region[rc[0]][rc[1]] = "tick"
    colors = {
        "frame": BGR["black"],
        "guard": BGR["white"],
        "data": (180, 140, 90),
        "calibration": (80, 80, 220),
        "beacon": BGR["green"],
        "tick": BGR["red"],
    }
    for r in range(GRID):
        for c in range(GRID):
            y, x = r * module_px, c * module_px
            if (r, c) in BEACON_AT:
                color = BGR[BEACON_AT[(r, c)]]
            else:
                color = colors[region[r][c]]
            marker[y : y + module_px, x : x + module_px] = color
            cv2.rectangle(
                marker,
                (x, y),
                (x + module_px - 1, y + module_px - 1),
                (40, 40, 40),
                1,
            )
    legend = [
        ("frame", "Black frame: find the square"),
        ("guard", "White guard: rejects ArUco bit grids"),
        ("beacon", "Beacons: green / yellow / cyan / magenta"),
        ("tick", "Color ticks: 16-bit MAC of the payload"),
        ("data", "Data blocks: 15 RS symbols, seed-placed"),
        ("calibration", "Calibration checker, fixed"),
    ]
    pad = 28
    legend_w = 560
    canvas = np.full((marker.shape[0] + pad * 2, marker.shape[1] + legend_w + pad * 2, 3), 248, np.uint8)
    canvas[pad : pad + marker.shape[0], pad : pad + marker.shape[1]] = marker
    cv2.putText(
        canvas,
        "Layout guide, not a scannable code",
        (pad, 22),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.5,
        (20, 20, 20),
        1,
        cv2.LINE_AA,
    )
    lx = pad + marker.shape[1] + 24
    for i, (key, text) in enumerate(legend):
        y = pad + 36 + i * 52
        cv2.rectangle(canvas, (lx, y - 18), (lx + 28, y + 10), colors[key], -1)
        cv2.rectangle(canvas, (lx, y - 18), (lx + 28, y + 10), (40, 40, 40), 1)
        cv2.putText(
            canvas,
            text,
            (lx + 40, y + 4),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.48,
            (20, 20, 20),
            1,
            cv2.LINE_AA,
        )
    return canvas
