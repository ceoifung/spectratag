import cv2
import numpy as np

from spectratag.detect import classify_bgr, decode_image, order_corners
from spectratag.layout import BGR
from spectratag.render import generate_marker, render_sheet
from spectratag.selftest import DEMO_SEED, run_cases


def test_palette_classifies_to_its_own_name():
    for name, bgr in BGR.items():
        assert classify_bgr(bgr) == name


def test_order_corners_is_clockwise_from_top_left():
    raw = np.float32([[80, 10], [10, 10], [10, 90], [80, 90]])
    ordered = order_corners(raw)
    assert np.allclose(ordered, [[10, 10], [80, 10], [80, 90], [10, 90]])


def test_clean_corners_and_rotations():
    module_px = 20
    quiet = 1
    image = generate_marker(42, DEMO_SEED, module_px=module_px, quiet_modules=quiet)
    side = 12 * module_px
    origin = quiet * module_px
    expected = np.float32(
        [
            [origin, origin],
            [origin + side, origin],
            [origin + side, origin + side],
            [origin, origin + side],
        ]
    )
    found = decode_image(image, DEMO_SEED)
    assert len(found) == 1
    assert found[0].payload == 42
    assert found[0].color_verified is True
    assert found[0].errors_corrected == 0
    assert np.allclose(found[0].corners, expected, atol=4)

    rotated = cv2.rotate(image, cv2.ROTATE_90_CLOCKWISE)
    height = image.shape[0]

    def turned(x, y):
        return (height - 1 - y, x)

    found = decode_image(rotated, DEMO_SEED)
    assert len(found) == 1 and found[0].payload == 42
    moved = np.float32([turned(x, y) for x, y in expected])
    assert np.allclose(found[0].corners, moved, atol=5)


def test_grayscale_skips_color_verification():
    image = generate_marker(42, DEMO_SEED, module_px=28)
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    found = decode_image(gray, DEMO_SEED)
    assert len(found) == 1
    assert found[0].payload == 42
    assert found[0].color_verified is None


def test_selftest_cases():
    results = run_cases(DEMO_SEED, module_px=28)
    failed = [item for item in results if not item.ok]
    assert not failed, "\n".join(f"{item.name}: {item.detail}" for item in failed)


def test_stock_aruco_and_qr_do_not_read_the_payload():
    image = generate_marker(42, DEMO_SEED, module_px=40)
    dictionaries = [
        "DICT_4X4_50",
        "DICT_4X4_250",
        "DICT_5X5_100",
        "DICT_6X6_250",
        "DICT_7X7_100",
        "DICT_ARUCO_ORIGINAL",
        "DICT_APRILTAG_36h11",
    ]
    for name in dictionaries:
        dictionary = cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, name))
        detector = cv2.aruco.ArucoDetector(dictionary, cv2.aruco.DetectorParameters())
        _corners, ids, _rejected = detector.detectMarkers(image)
        assert ids is None or len(ids) == 0, name
    qr = cv2.QRCodeDetector()
    text, _points, _straight = qr.detectAndDecode(image)
    assert text == ""


def test_blank_and_noise_do_not_decode():
    rng = np.random.default_rng(0)
    images = [
        np.full((400, 400, 3), 255, np.uint8),
        np.zeros((400, 400, 3), np.uint8),
        rng.integers(0, 255, (480, 640, 3), dtype=np.uint8),
    ]
    for image in images:
        assert decode_image(image, DEMO_SEED) == []


def test_sheet_roundtrip_without_labels():
    payloads = [8, 3, 11, 100]
    sheet = render_sheet(payloads, DEMO_SEED, module_px=24, columns=2, labels=False)
    found = sorted(det.payload for det in decode_image(sheet, DEMO_SEED))
    assert found == sorted(payloads)
