"""Payload framing, the secret placement, and the pure-python decode step.

Pipeline, same one the generator and the decoder share:

    payload (16 bits)
      -> CRC-8 over b"ST1" + payload
      -> 6 nibbles
      -> RS(15, 6) codeword
      -> per-symbol XOR mask, mirror, and rotation from the seed
      -> place into 15 of the 16 core blocks through a seed permutation

The color ticks are not part of that codeword. They repeat a 16-bit MAC
of the payload so a second, independent read can confirm the seed.
"""

from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass
from functools import lru_cache

from spectratag.layout import (
    BEACON_AT,
    CALIBRATION_BITS,
    CALIBRATION_BLOCK,
    FORMAT_ID,
    GRID,
    N_DATA_SYMBOLS,
    N_SYMBOLS,
    PAYLOAD_MAX,
    PAYLOAD_MIN,
    TICK_AT,
    TICK_PALETTE,
    block_origin,
    iter_border_cells,
    iter_white_ring_cells,
)
from spectratag.rs import rs_decode, rs_encode


def check_payload(payload: int) -> None:
    if isinstance(payload, bool) or not isinstance(payload, int):
        raise TypeError("payload must be an int")
    if not PAYLOAD_MIN <= payload <= PAYLOAD_MAX:
        raise ValueError(f"payload must be in {PAYLOAD_MIN}..{PAYLOAD_MAX}")


def check_seed(seed: str) -> None:
    if not isinstance(seed, str) or seed == "":
        raise ValueError("seed must be a non-empty string")


def crc8(data: bytes) -> int:
    """CRC-8/SMBUS: poly 0x07, init 0x00, no reflection."""
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            if crc & 0x80:
                crc = ((crc << 1) & 0xFF) ^ 0x07
            else:
                crc = (crc << 1) & 0xFF
    return crc


def data_nibbles(payload: int) -> list[int]:
    body = payload.to_bytes(2, "big")
    raw = body + bytes([crc8(b"ST1" + body)])
    nibbles: list[int] = []
    for byte in raw:
        nibbles.append(byte >> 4)
        nibbles.append(byte & 0x0F)
    return nibbles


def payload_from_data(nibbles: list[int]) -> int | None:
    if len(nibbles) != N_DATA_SYMBOLS:
        return None
    raw = bytes(((nibbles[i] << 4) | nibbles[i + 1]) & 0xFF for i in (0, 2, 4))
    body, check = raw[:2], raw[2]
    if crc8(b"ST1" + body) != check:
        return None
    return int.from_bytes(body, "big")


def mac16(seed: str, payload: int) -> int:
    digest = hmac.new(
        seed.encode("utf-8"),
        FORMAT_ID.encode("ascii") + b"|mac|" + payload.to_bytes(2, "big"),
        hashlib.sha256,
    ).digest()
    return int.from_bytes(digest[:2], "big")


def _stream(seed: str, label: str, nbytes: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < nbytes:
        block = hashlib.sha256(
            f"{FORMAT_ID}|{label}|{counter}|{seed}".encode("utf-8")
        ).digest()
        out.extend(block)
        counter += 1
    return bytes(out[:nbytes])


def _permutation(n: int, seed: str, label: str) -> tuple[int, ...]:
    data = _stream(seed, label, max(2, (n - 1) * 2))
    idx = list(range(n))
    offset = 0
    for i in range(n - 1, 0, -1):
        span = i + 1
        choice = int.from_bytes(data[offset : offset + 2], "big") % span
        offset += 2
        idx[i], idx[choice] = idx[choice], idx[i]
    return tuple(idx)


@dataclass(frozen=True)
class KeyMaterial:
    """Secret placement derived from the seed. `perm[s]` is the core block of symbol s."""

    perm: tuple[int, ...]
    masks: tuple[int, ...]
    rots: tuple[int, ...]
    mirrors: tuple[int, ...]
    palette: tuple[str, str, str, str]

    def tick_color(self, dibit: int) -> str:
        return self.palette[dibit]


@lru_cache(maxsize=64)
def derive_key(seed: str) -> KeyMaterial:
    check_seed(seed)
    perm = _permutation(N_SYMBOLS, seed, "perm")
    mask_bytes = _stream(seed, "mask", N_SYMBOLS)
    rot_bytes = _stream(seed, "rot", N_SYMBOLS)
    mirror_bytes = _stream(seed, "mirror", N_SYMBOLS)
    order = _permutation(4, seed, "palette")
    palette = tuple(TICK_PALETTE[i] for i in order)
    return KeyMaterial(
        perm=perm,
        masks=tuple(b & 0x0F for b in mask_bytes),
        rots=tuple(b % 4 for b in rot_bytes),
        mirrors=tuple(b & 1 for b in mirror_bytes),
        palette=(palette[0], palette[1], palette[2], palette[3]),
    )


def _rotate_cw(bits: list[int]) -> list[int]:
    b0, b1, b2, b3 = bits
    return [b2, b0, b3, b1]


def _mirror_h(bits: list[int]) -> list[int]:
    b0, b1, b2, b3 = bits
    return [b1, b0, b3, b2]


def apply_transform(bits: list[int], rot: int, mirror: int) -> list[int]:
    out = list(bits)
    if mirror:
        out = _mirror_h(out)
    for _ in range(rot % 4):
        out = _rotate_cw(out)
    return out


def invert_transform(bits: list[int], rot: int, mirror: int) -> list[int]:
    out = list(bits)
    for _ in range((-rot) % 4):
        out = _rotate_cw(out)
    if mirror:
        out = _mirror_h(out)
    return out


def nibble_to_bits(nibble: int) -> list[int]:
    return [(nibble >> shift) & 1 for shift in (3, 2, 1, 0)]


def bits_to_nibble(bits: list[int]) -> int:
    value = 0
    for bit in bits:
        value = (value << 1) | (1 if bit else 0)
    return value


def _bit(bits, r: int, c: int) -> int:
    return 1 if int(bits[r][c]) else 0


def read_block_bits(bits, block: int) -> list[int]:
    r0, c0 = block_origin(block)
    out = []
    for index in range(4):
        dr, dc = divmod(index, 2)
        out.append(_bit(bits, r0 + dr, c0 + dc))
    return out


def _write_block(grid: list[list[str]], block: int, bits: list[int]) -> None:
    r0, c0 = block_origin(block)
    for index, bit in enumerate(bits):
        dr, dc = divmod(index, 2)
        grid[r0 + dr][c0 + dc] = "black" if bit else "white"


def build_modules(payload: int, seed: str) -> list[list[str]]:
    check_payload(payload)
    key = derive_key(seed)
    codeword = rs_encode(data_nibbles(payload))
    grid = [["white" for _ in range(GRID)] for _ in range(GRID)]
    for r, c in iter_border_cells():
        grid[r][c] = "black"
    for symbol, nibble in enumerate(codeword):
        scrambled = nibble ^ key.masks[symbol]
        bits = apply_transform(nibble_to_bits(scrambled), key.rots[symbol], key.mirrors[symbol])
        _write_block(grid, key.perm[symbol], bits)
    _write_block(grid, CALIBRATION_BLOCK, list(CALIBRATION_BITS))
    for (r, c), name in BEACON_AT.items():
        grid[r][c] = name
    mac = mac16(seed, payload)
    for index, (r, c) in enumerate(TICK_AT):
        dibit = (mac >> (14 - 2 * index)) & 0b11
        grid[r][c] = key.tick_color(dibit)
    return grid


def structure_ok(bits, min_ratio: float = 0.72) -> bool:
    """Black frame and white guard are intact enough to be this marker family."""
    border = list(iter_border_cells())
    dark = sum(_bit(bits, r, c) for r, c in border)
    if dark / len(border) < min_ratio:
        return False
    ring = list(iter_white_ring_cells())
    light = sum(1 - _bit(bits, r, c) for r, c in ring)
    return light / len(ring) >= min_ratio


_CHROMATIC = {"red", "green", "blue", "yellow", "cyan", "magenta"}


def color_check(colors, seed: str, payload: int, key: KeyMaterial) -> tuple[bool | None, int]:
    """Return `(verified, mismatches)`.

    `verified` is None when too few ticks still look chromatic, which is
    what a grayscale photo or a badly lit one looks like. Color never
    decides the payload; the caller only reports the flag.
    """
    mac = mac16(seed, payload)
    inverse = {color: dibit for dibit, color in enumerate(key.palette)}
    mismatches = 0
    chromatic = 0
    for index, (r, c) in enumerate(TICK_AT):
        seen = colors[r][c]
        if seen in _CHROMATIC:
            chromatic += 1
        expected = (mac >> (14 - 2 * index)) & 0b11
        if inverse.get(seen) != expected:
            mismatches += 1
    if chromatic < 6:
        return None, mismatches
    return mismatches <= 1, mismatches


@dataclass
class SymbolRead:
    payload: int
    errors_corrected: int
    color_verified: bool | None
    beacon_score: int
    calibration_distance: int
    color_mismatches: int


def _accept(errors: int, beacon_score: int, calibration_distance: int) -> bool:
    """Accept a CRC-valid read.

    A clean calibration checker is enough on its own, including grayscale
    photos where the beacons have lost their hue. If that checker is
    damaged, the orientation beacons have to agree before a heavily
    corrected codeword is trusted.
    """
    if errors > 4:
        return False
    if calibration_distance <= 1:
        return True
    if beacon_score >= 3 and errors <= 4:
        return True
    if beacon_score >= 2 and errors <= 2:
        return True
    return False


def try_decode(bits, colors, seed: str) -> SymbolRead | None:
    """Decode one upright module grid. `bits[r][c]` is 1 when the cell is dark."""
    check_seed(seed)
    if not structure_ok(bits):
        return None
    key = derive_key(seed)
    beacon_score = sum(1 for (r, c), name in BEACON_AT.items() if colors[r][c] == name)
    calibration = read_block_bits(bits, CALIBRATION_BLOCK)
    calibration_distance = sum(a != b for a, b in zip(calibration, CALIBRATION_BITS))
    # Random quads rarely match the checker. Skip the expensive search there.
    max_errors = 4 if calibration_distance <= 1 or beacon_score >= 2 else 2
    received = []
    for symbol in range(N_SYMBOLS):
        raw = read_block_bits(bits, key.perm[symbol])
        plain = invert_transform(raw, key.rots[symbol], key.mirrors[symbol])
        received.append(bits_to_nibble(plain) ^ key.masks[symbol])
    corrected = rs_decode(received, max_errors=max_errors)
    if corrected is None:
        return None
    codeword, errors = corrected
    payload = payload_from_data(codeword[:N_DATA_SYMBOLS])
    if payload is None or not _accept(errors, beacon_score, calibration_distance):
        return None
    verified, mismatches = color_check(colors, seed, payload, key)
    return SymbolRead(
        payload=payload,
        errors_corrected=errors,
        color_verified=verified,
        beacon_score=beacon_score,
        calibration_distance=calibration_distance,
        color_mismatches=mismatches,
    )
