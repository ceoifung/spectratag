"""Synthetic photos used by the command-line self-test and the unit tests."""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from spectratag.codec import check_seed
from spectratag.detect import decode_image
from spectratag.layout import block_origin
from spectratag.render import generate_marker, render_sheet

DEMO_SEED = "sample-secret"


@dataclass
class CaseResult:
    name: str
    ok: bool
    detail: str


def _jpeg(image: np.ndarray, quality: int) -> np.ndarray:
    ok, buf = cv2.imencode(".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    if not ok:
        raise RuntimeError("jpeg encode failed")
    decoded = cv2.imdecode(buf, cv2.IMREAD_COLOR)
    if decoded is None:
        raise RuntimeError("jpeg decode failed")
    return decoded


def _gradient(image: np.ndarray, left: float, right: float) -> np.ndarray:
    ramp = np.linspace(left, right, image.shape[1], dtype=np.float32)
    shaded = image.astype(np.float32) * ramp[None, :, None]
    return np.clip(shaded, 0, 255).astype(np.uint8)


def _brightness(image: np.ndarray, factor: float) -> np.ndarray:
    return np.clip(image.astype(np.float32) * factor, 0, 255).astype(np.uint8)


def occlude_blocks(
    image: np.ndarray,
    blocks: list[int],
    module_px: int,
    quiet_modules: int,
    color: tuple[int, int, int] = (30, 30, 30),
) -> np.ndarray:
    """Paint whole core blocks. Each painted block is one Reed–Solomon symbol error."""
    out = image.copy()
    for block in blocks:
        r0, c0 = block_origin(block)
        y = (quiet_modules + r0) * module_px
        x = (quiet_modules + c0) * module_px
        out[y : y + 2 * module_px, x : x + 2 * module_px] = color
    return out


def paste_marker(canvas: np.ndarray, marker: np.ndarray, dst: np.ndarray) -> np.ndarray:
    """Warp `marker` so its corners land on `dst` (TL, TR, BR, BL)."""
    height, width = marker.shape[:2]
    src = np.float32([[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]])
    transform = cv2.getPerspectiveTransform(src, np.asarray(dst, dtype=np.float32))
    warped = cv2.warpPerspective(marker, transform, (canvas.shape[1], canvas.shape[0]))
    mask = cv2.warpPerspective(
        np.full((height, width), 255, np.uint8),
        transform,
        (canvas.shape[1], canvas.shape[0]),
    )
    out = canvas.copy()
    fg = mask > 0
    out[fg] = warped[fg]
    return out


def cluttered_canvas(size: int, seed: int, background: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    canvas = np.full((size, size, 3), background, np.uint8)
    for _ in range(18):
        x1, y1 = rng.integers(0, size, size=2)
        x2, y2 = rng.integers(0, size, size=2)
        color = rng.integers(0, 255, size=3).tolist()
        cv2.rectangle(canvas, (int(x1), int(y1)), (int(x2), int(y2)), color, -1)
    noise = rng.integers(0, 18, canvas.shape, dtype=np.uint8)
    return cv2.add(canvas, noise)


def _payloads_of(image: np.ndarray, seed: str) -> list[int]:
    return [det.payload for det in decode_image(image, seed)]


def _expect_only(payloads: list[int], expected: list[int]) -> tuple[bool, str]:
    if sorted(payloads) == sorted(expected):
        return True, "payloads " + ",".join(str(p) for p in expected)
    return False, f"got {payloads}, expected {expected}"


def run_cases(seed: str = DEMO_SEED, module_px: int = 30) -> list[CaseResult]:
    """Decode a stack of synthetic photos. A wrong payload is a failure."""
    check_seed(seed)
    quiet = 1
    marker = generate_marker(42, seed, module_px=module_px, quiet_modules=quiet)
    other = generate_marker(7, seed, module_px=module_px, quiet_modules=quiet)
    results: list[CaseResult] = []

    def check(name: str, image: np.ndarray, expected: list[int]) -> None:
        got = _payloads_of(image, seed)
        # A damaged photo may be missed. It must not come back as a different id.
        if any(payload not in expected for payload in got):
            results.append(CaseResult(name, False, f"wrong id {got}"))
            return
        ok, detail = _expect_only(got, expected)
        results.append(CaseResult(name, ok, detail if ok else f"missed ({detail})"))

    check("clean", marker, [42])
    check("rot90", cv2.rotate(marker, cv2.ROTATE_90_CLOCKWISE), [42])
    check("rot180", cv2.rotate(marker, cv2.ROTATE_180), [42])
    check("rot270", cv2.rotate(marker, cv2.ROTATE_90_COUNTERCLOCKWISE), [42])
    gray = cv2.cvtColor(cv2.cvtColor(marker, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
    check("grayscale", gray, [42])
    check("dim", _brightness(marker, 0.55), [42])
    check("bright", _brightness(marker, 1.35), [42])
    check("jpeg40", _jpeg(marker, 40), [42])
    check("blur", cv2.GaussianBlur(marker, (5, 5), 0), [42])
    check("gradient", _gradient(marker, 0.42, 1.45), [42])
    check("occlude-3", occlude_blocks(marker, [0, 5, 10], module_px, quiet), [42])
    check("occlude-4", occlude_blocks(marker, [0, 1, 2, 3], module_px, quiet), [42])

    kernel = np.zeros((9, 9), np.float32)
    kernel[4, :] = 1.0 / 9.0
    check("motion-blur", cv2.filter2D(marker, -1, kernel), [42])

    rng = np.random.default_rng(1)
    noisy = np.clip(marker.astype(np.float32) + rng.normal(0, 10, marker.shape), 0, 255).astype(np.uint8)
    check("noise", noisy, [42])

    wrong = _payloads_of(marker, seed + "-other")
    results.append(
        CaseResult(
            "wrong-seed",
            wrong == [],
            "rejected" if wrong == [] else f"false accept {wrong}",
        )
    )

    light = cluttered_canvas(980, seed=3, background=188)
    light = paste_marker(light, marker, np.float32([[150, 130], [560, 80], [640, 470], [120, 520]]))
    light = cv2.GaussianBlur(light, (3, 3), 0)
    check("perspective", light, [42])

    dark = cluttered_canvas(980, seed=5, background=28)
    dark = paste_marker(dark, marker, np.float32([[200, 160], [620, 140], [600, 560], [180, 520]]))
    check("dark-scene", dark, [42])

    pair = cluttered_canvas(1100, seed=8, background=200)
    pair = paste_marker(pair, marker, np.float32([[60, 80], [460, 70], [470, 430], [80, 450]]))
    pair = paste_marker(pair, other, np.float32([[600, 520], [1020, 560], [980, 980], [560, 930]]))
    check("two-markers", pair, [42, 7])

    sheet = render_sheet([1, 2, 3, 4, 5, 6], seed, module_px=26, columns=3, labels=False)
    check("sheet", sheet, [1, 2, 3, 4, 5, 6])
    labeled = render_sheet([1, 2, 3, 4], seed, module_px=26, columns=2, labels=True)
    check("sheet-labels", labeled, [1, 2, 3, 4])

    # Five damaged symbols is outside the correction radius. Missing is fine;
    # inventing a different task number is not.
    heavy = occlude_blocks(marker, [0, 1, 2, 3, 4], module_px, quiet)
    heavy_ids = _payloads_of(heavy, seed)
    results.append(
        CaseResult(
            "occlude-5-reject",
            heavy_ids == [] or heavy_ids == [42],
            "rejected" if heavy_ids == [] else f"still read {heavy_ids}",
        )
    )
    return results


def format_report(results: list[CaseResult]) -> str:
    width = max(len(item.name) for item in results)
    lines = []
    for item in results:
        flag = "OK  " if item.ok else "FAIL"
        lines.append(f"{flag}  {item.name:<{width}}  {item.detail}")
    passed = sum(item.ok for item in results)
    lines.append(f"{passed}/{len(results)} passed")
    return "\n".join(lines)
