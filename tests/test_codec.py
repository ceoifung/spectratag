import random

from spectratag.codec import (
    apply_transform,
    build_modules,
    crc8,
    derive_key,
    invert_transform,
    try_decode,
)
from spectratag.layout import (
    BEACON_AT,
    CALIBRATION_BITS,
    CALIBRATION_BLOCK,
    GRID,
    TICK_AT,
    block_origin,
)


def _modules_to_obs(modules: list[list[str]]):
    bits = [[1 if modules[r][c] == "black" else 0 for c in range(GRID)] for r in range(GRID)]
    return bits, modules


def test_crc8_smbus_check_value():
    assert crc8(b"123456789") == 0xF4


def test_block_transform_roundtrip():
    for rot in range(4):
        for mirror in (0, 1):
            for value in range(16):
                bits = [(value >> shift) & 1 for shift in (3, 2, 1, 0)]
                assert invert_transform(apply_transform(bits, rot, mirror), rot, mirror) == bits


def test_key_permutation_covers_data_blocks():
    key = derive_key("venue-key")
    assert sorted(key.perm) == list(range(15))
    assert len(set(key.palette)) == 4


def test_symbol_roundtrip_many_payloads():
    seed = "venue-key"
    payloads = list(range(80)) + [255, 1000, 4095, 65535]
    for payload in payloads:
        bits, colors = _modules_to_obs(build_modules(payload, seed))
        read = try_decode(bits, colors, seed)
        assert read is not None
        assert read.payload == payload
        assert read.errors_corrected == 0
        assert read.color_verified is True
        assert read.beacon_score == 4
        assert read.calibration_distance == 0


def test_wrong_seed_is_rejected():
    bits, colors = _modules_to_obs(build_modules(42, "one"))
    assert try_decode(bits, colors, "two") is None


def test_four_symbol_errors_still_decode():
    seed = "venue-key"
    modules = build_modules(99, seed)
    bits, colors = _modules_to_obs(modules)
    for block in (0, 1, 2, 3):
        r0, c0 = block_origin(block)
        for dr in range(2):
            for dc in range(2):
                bits[r0 + dr][c0 + dc] ^= 1
    read = try_decode(bits, colors, seed)
    assert read is not None
    assert read.payload == 99
    assert read.errors_corrected == 4


def test_calibration_block_is_the_fixed_checker():
    modules = build_modules(3, "venue-key")
    r0, c0 = block_origin(CALIBRATION_BLOCK)
    bits = []
    for index in range(4):
        dr, dc = divmod(index, 2)
        bits.append(1 if modules[r0 + dr][c0 + dc] == "black" else 0)
    assert tuple(bits) == CALIBRATION_BITS
    for (r, c), name in BEACON_AT.items():
        assert modules[r][c] == name
    assert all(modules[r][c] != "white" for r, c in TICK_AT)


def test_different_payloads_look_different():
    rng = random.Random(1)
    seed = "venue-key"
    seen = set()
    for _ in range(30):
        payload = rng.randrange(65536)
        modules = build_modules(payload, seed)
        core = tuple(modules[r][c] for r in range(2, 10) for c in range(2, 10))
        assert core not in seen
        seen.add(core)
