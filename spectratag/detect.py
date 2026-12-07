"""Find SpectraTag markers in a BGR image and read their payloads.

The vision steps follow ArUco: threshold, keep convex quads, warp each
quad back to a square, sample a module grid. Orientation is recovered by
trying the four rotations; the CRC and the calibration checker decide
which rotation is real. Color beacons make the right rotation obvious
when the light is good, and the decoder still works without them.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from spectratag.codec import SymbolRead, try_decode
from spectratag.layout import BGR, GRID, iter_border_cells, iter_white_ring_cells

_SAMPLE_CELL = 16
_HUE_RADIUS = 12
_REFS: list[tuple[str, int]] | None = None


def _hue_refs() -> list[tuple[str, int]]:
    global _REFS
    if _REFS is None:
        refs = []
        for name, bgr in BGR.items():
            if name in ("black", "white"):
                continue
            pixel = np.uint8([[bgr]])
            hue = int(cv2.cvtColor(pixel, cv2.COLOR_BGR2HSV)[0, 0, 0])
            refs.append((name, hue))
        _REFS = refs
    return _REFS


def _hue_distance(a: int, b: int) -> int:
    delta = abs(a - b) % 180
    return min(delta, 180 - delta)


def classify_bgr(bgr) -> str:
    """Map one BGR pixel to a palette name, black, or white."""
    vec = np.clip(np.round(np.asarray(bgr, dtype=np.float32)), 0, 255).astype(np.uint8)
    hsv = cv2.cvtColor(vec.reshape(1, 1, 3), cv2.COLOR_BGR2HSV)[0, 0]
    hue, sat, val = int(hsv[0]), int(hsv[1]), int(hsv[2])
    if sat < 45:
        return "white" if val >= 100 else "black"
    best_name = "black"
    best_distance = 999
    for name, ref in _hue_refs():
        distance = _hue_distance(hue, ref)
        if distance < best_distance:
            best_name = name
            best_distance = distance
    if best_distance > _HUE_RADIUS:
        return "white" if val >= 100 else "black"
    return best_name


def _gray_from_bgr(medians: np.ndarray) -> np.ndarray:
    blue, green, red = medians[:, :, 0], medians[:, :, 1], medians[:, :, 2]
    return 0.114 * blue + 0.587 * green + 0.299 * red


def _bits_from_gray(gray: np.ndarray) -> list[list[int]]:
    """Threshold each module against the nearest frame and guard samples.

    A side light or a soft shadow scales a whole neighborhood. Comparing
    a cell with the black frame and the white guard next to it tracks
    that scale; one global threshold does not.
    """
    black = [(r, c, float(gray[r, c])) for r, c in iter_border_cells()]
    white = [(r, c, float(gray[r, c])) for r, c in iter_white_ring_cells()]

    def level(r: int, c: int, samples: list[tuple[int, int, float]]) -> float:
        nearest = sorted(samples, key=lambda item: (item[0] - r) ** 2 + (item[1] - c) ** 2)[:5]
        weight_sum = 0.0
        value_sum = 0.0
        for sr, sc, sv in nearest:
            weight = 1.0 / (((sr - r) ** 2 + (sc - c) ** 2) ** 0.5 + 0.4)
            weight_sum += weight
            value_sum += weight * sv
        return value_sum / weight_sum

    bits: list[list[int]] = []
    for r in range(GRID):
        row = []
        for c in range(GRID):
            threshold = 0.5 * (level(r, c, black) + level(r, c, white))
            row.append(1 if float(gray[r, c]) < threshold else 0)
        bits.append(row)
    return bits


def _colors_from_medians(medians: np.ndarray) -> list[list[str]]:
    return [[classify_bgr(medians[r, c]) for c in range(GRID)] for r in range(GRID)]


def _contrast(gray: np.ndarray) -> float:
    border = [float(gray[r, c]) for r, c in iter_border_cells()]
    ring = [float(gray[r, c]) for r, c in iter_white_ring_cells()]
    return float(np.median(ring) - np.median(border))


def ensure_bgr(image: np.ndarray) -> np.ndarray:
    if not isinstance(image, np.ndarray) or image.size == 0:
        raise ValueError("image must be a non-empty numpy array")
    if image.ndim == 2:
        return cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
    if image.ndim != 3:
        raise ValueError("image must be grayscale or BGR")
    channels = image.shape[2]
    if channels == 4:
        return cv2.cvtColor(image, cv2.COLOR_BGRA2BGR)
    if channels == 3:
        return image
    raise ValueError(f"unsupported channel count: {channels}")


def order_corners(points: np.ndarray) -> np.ndarray:
    """Return four corners as top-left, top-right, bottom-right, bottom-left.

    The first corner is the one nearest the image top-left, so a rotated
    marker still needs the four-way search. Clockwise order is what the
    warp expects in image coordinates (y grows downward).
    """
    pts = np.asarray(points, dtype=np.float32).reshape(4, 2)
    center = pts.mean(axis=0)
    angles = np.arctan2(pts[:, 1] - center[1], pts[:, 0] - center[0])
    pts = pts[np.argsort(angles)]
    signed = 0.0
    for i in range(4):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % 4]
        signed += float(x1 * y2 - x2 * y1)
    if signed < 0:
        pts = np.ascontiguousarray(pts[::-1])
    start = int(np.argmin(pts.sum(axis=1)))
    return np.ascontiguousarray(np.roll(pts, -start, axis=0))


def _quad_shape_ok(pts: np.ndarray) -> bool:
    sides = [float(np.linalg.norm(pts[(i + 1) % 4] - pts[i])) for i in range(4)]
    short = min(sides)
    if short < 24:
        return False
    if max(sides) / short > 5.0:
        return False
    return cv2.contourArea(pts) >= 400


def _refine(gray: np.ndarray, pts: np.ndarray) -> np.ndarray:
    if gray.dtype != np.uint8:
        return pts
    try:
        refined = cv2.cornerSubPix(
            gray,
            pts.reshape(-1, 1, 2),
            (4, 4),
            (-1, -1),
            (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 0.05),
        )
    except cv2.error:
        return pts
    return np.ascontiguousarray(refined.reshape(4, 2), dtype=np.float32)


def find_quads(gray: np.ndarray) -> list[np.ndarray]:
    """Candidate marker outlines, largest first, near-duplicates removed."""
    height, width = gray.shape[:2]
    image_area = float(height * width)
    blur = cv2.GaussianBlur(gray, (3, 3), 0)
    block = 31 if min(height, width) >= 80 else 15
    binaries = [
        cv2.adaptiveThreshold(
            blur,
            255,
            cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY_INV,
            block,
            7,
        )
    ]
    _, otsu = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    binaries.append(otsu)
    found: list[np.ndarray] = []
    for binary in binaries:
        contours, _hier = cv2.findContours(binary, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        for contour in contours:
            area = cv2.contourArea(contour)
            if area < 400 or area > image_area * 0.92:
                continue
            peri = cv2.arcLength(contour, True)
            approx = None
            for scale in (0.02, 0.04, 0.06):
                candidate = cv2.approxPolyDP(contour, scale * peri, True)
                if len(candidate) == 4 and cv2.isContourConvex(candidate):
                    approx = candidate
                    break
            if approx is None:
                continue
            pts = order_corners(approx.reshape(4, 2))
            if _quad_shape_ok(pts):
                found.append(pts)
    found.sort(key=lambda quad: -cv2.contourArea(quad))
    kept: list[np.ndarray] = []
    for quad in found:
        center = quad.mean(axis=0)
        side = _side_length(quad)
        # Only collapse duplicates of the same edge. A white sticker and the
        # black frame inside it share a center but not a size; both must stay.
        duplicate = False
        for other in kept:
            other_side = _side_length(other)
            close = float(np.linalg.norm(center - other.mean(axis=0))) < 0.25 * max(side, other_side)
            similar = min(side, other_side) / max(side, other_side) > 0.92
            if close and similar:
                duplicate = True
                break
        if duplicate:
            continue
        kept.append(_refine(gray, quad))
        if len(kept) >= 40:
            break
    return kept


def _side_length(quad: np.ndarray) -> float:
    return float(np.mean([np.linalg.norm(quad[(i + 1) % 4] - quad[i]) for i in range(4)]))


def sample_medians(image: np.ndarray, corners: np.ndarray) -> np.ndarray | None:
    """Warp `corners` to a square and return a 12x12x3 median-BGR grid."""
    side = _SAMPLE_CELL * GRID
    destination = np.float32(
        [[0, 0], [side - 1, 0], [side - 1, side - 1], [0, side - 1]]
    )
    try:
        transform = cv2.getPerspectiveTransform(np.asarray(corners, dtype=np.float32), destination)
        warped = cv2.warpPerspective(image, transform, (side, side), flags=cv2.INTER_LINEAR)
    except cv2.error:
        return None
    scale = (side - 1) / GRID
    half = max(1, int(round(scale * 0.22)))
    medians = np.zeros((GRID, GRID, 3), np.float32)
    height, width = warped.shape[:2]
    for r in range(GRID):
        for c in range(GRID):
            cy = int(round((r + 0.5) * scale))
            cx = int(round((c + 0.5) * scale))
            y0, y1 = max(0, cy - half), min(height, cy + half + 1)
            x0, x1 = max(0, cx - half), min(width, cx + half + 1)
            patch = warped[y0:y1, x0:x1]
            if patch.size == 0:
                return None
            medians[r, c] = np.median(patch.reshape(-1, 3), axis=0)
    return medians


def _rank(read: SymbolRead) -> tuple[int, int, int, int]:
    return (
        read.beacon_score,
        1 if read.color_verified is True else 0,
        -read.errors_corrected,
        -read.calibration_distance,
    )


@dataclass
class Detection:
    """One marker. `corners` is canonical TL, TR, BR, BL in image pixels."""

    payload: int
    corners: np.ndarray
    errors_corrected: int
    color_verified: bool | None
    beacon_score: int
    calibration_distance: int
    color_mismatches: int

    def to_dict(self) -> dict:
        corners = [[round(float(x), 3), round(float(y), 3)] for x, y in self.corners]
        return {
            "payload": self.payload,
            "errors_corrected": self.errors_corrected,
            "color_verified": self.color_verified,
            "beacon_score": self.beacon_score,
            "calibration_distance": self.calibration_distance,
            "color_mismatches": self.color_mismatches,
            "corners": corners,
        }


def _read_oriented(medians: np.ndarray, seed: str) -> tuple[SymbolRead, int] | None:
    """Try four rotations. Return the winning read and its CCW quarter-turns."""
    hits: list[tuple[SymbolRead, int]] = []
    for turn in range(4):
        oriented = np.rot90(medians, turn)
        gray = _gray_from_bgr(oriented)
        if _contrast(gray) < 12.0:
            continue
        read = try_decode(_bits_from_gray(gray), _colors_from_medians(oriented), seed)
        if read is not None:
            hits.append((read, turn))
    if not hits:
        return None
    hits.sort(key=lambda item: _rank(item[0]), reverse=True)
    best, turn = hits[0]
    tied = [item for item in hits if _rank(item[0]) == _rank(best)]
    payloads = {item[0].payload for item in tied}
    if len(payloads) > 1:
        return None
    return best, turn


def decode_image(image: np.ndarray, seed: str) -> list[Detection]:
    """Detect every SpectraTag in `image` that decodes under `seed`.

    `image` is grayscale or BGR, the same channel order `cv2.imread` and
    `generate_marker` use. The input array is not modified.
    """
    bgr = ensure_bgr(image)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    found: list[Detection] = []
    for quad in find_quads(gray):
        medians = sample_medians(bgr, quad)
        if medians is None:
            continue
        oriented = _read_oriented(medians, seed)
        if oriented is None:
            continue
        read, turn = oriented
        corners = np.roll(np.asarray(quad, dtype=np.float32), -turn, axis=0)
        found.append(
            Detection(
                payload=read.payload,
                corners=np.ascontiguousarray(corners, dtype=np.float32),
                errors_corrected=read.errors_corrected,
                color_verified=read.color_verified,
                beacon_score=read.beacon_score,
                calibration_distance=read.calibration_distance,
                color_mismatches=read.color_mismatches,
            )
        )
    found.sort(key=lambda det: _detection_rank(det), reverse=True)
    kept: list[Detection] = []
    for det in found:
        center = det.corners.mean(axis=0)
        side = float(np.mean([np.linalg.norm(det.corners[(i + 1) % 4] - det.corners[i]) for i in range(4)]))
        if any(float(np.linalg.norm(center - other.corners.mean(axis=0))) < 0.35 * side for other in kept):
            continue
        kept.append(det)
    kept.sort(key=lambda det: (float(det.corners[:, 1].min()), float(det.corners[:, 0].min())))
    return kept


def _detection_rank(det: Detection) -> tuple[int, int, int, int]:
    return (
        det.beacon_score,
        1 if det.color_verified is True else 0,
        -det.errors_corrected,
        -det.calibration_distance,
    )


def draw_detections(image: np.ndarray, detections: list[Detection]) -> np.ndarray:
    """Copy `image` and draw each marker's outline and payload."""
    canvas = ensure_bgr(image).copy()
    for det in detections:
        pts = np.round(det.corners).astype(np.int32).reshape(-1, 1, 2)
        cv2.polylines(canvas, [pts], True, (40, 180, 40), 2, cv2.LINE_AA)
        origin = pts.reshape(4, 2)[0]
        label = str(det.payload)
        cv2.putText(
            canvas,
            label,
            (int(origin[0]), max(16, int(origin[1]) - 6)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (20, 20, 180),
            2,
            cv2.LINE_AA,
        )
    return canvas
