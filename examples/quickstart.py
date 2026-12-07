"""Generate one marker and read it back.

    python examples/quickstart.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cv2

from spectratag import decode_image, generate_marker

SEED = "change-me"
PAYLOAD = 42


def main() -> None:
    marker = generate_marker(PAYLOAD, seed=SEED, module_px=36)
    cv2.imwrite("marker.png", marker)
    found = decode_image(marker, seed=SEED)
    for det in found:
        print(f"payload={det.payload} color_verified={det.color_verified}")
        print("corners TL TR BR BL =", det.corners.tolist())
    if not found:
        raise SystemExit("decode failed")


if __name__ == "__main__":
    main()
