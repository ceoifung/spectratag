"""Reed–Solomon over GF(16) for a 15-nibble SpectraTag codeword.

QR codes protect bytes with RS over GF(256). A SpectraTag symbol is a
2 by 2 block, which is one nibble, so the same idea is applied over
GF(16) where a codeword can be at most 15 symbols.

RS(15, 6) adds 9 parity nibbles. The minimum distance is 10, so any
pattern of up to 4 wrong blocks is still the unique closest codeword.
Decoding tries those patterns directly and solves a Vandermonde system
for the error values. Fifteen symbols is small enough that this search
is exact and stays simpler than a Berlekamp–Massey implementation.
"""

from __future__ import annotations

from itertools import combinations

N_SYMBOLS = 15
N_DATA = 6
N_PARITY = 9


class GF16:
    """GF(2^4) with the primitive polynomial x^4 + x + 1."""

    def __init__(self) -> None:
        self.exp = [0] * 30
        self.log = [-1] * 16
        x = 1
        for i in range(15):
            self.exp[i] = x
            self.log[x] = i
            x <<= 1
            if x & 0x10:
                x ^= 0x13
        if len(set(self.exp[:15])) != 15 or 0 in self.exp[:15]:
            raise RuntimeError("GF(16) element 2 is not primitive")
        for i in range(15, 30):
            self.exp[i] = self.exp[i - 15]

    def mul(self, a: int, b: int) -> int:
        if a == 0 or b == 0:
            return 0
        return self.exp[self.log[a] + self.log[b]]

    def inv(self, a: int) -> int:
        if a == 0:
            raise ZeroDivisionError("inverse of 0 in GF(16)")
        return self.exp[15 - self.log[a]]

    def pow(self, a: int, n: int) -> int:
        n %= 15
        if n == 0:
            return 1
        if a == 0:
            return 0
        return self.exp[(self.log[a] * n) % 15]


GF = GF16()
_GEN: list[int] | None = None


def _poly_mul(p: list[int], q: list[int]) -> list[int]:
    out = [0] * (len(p) + len(q) - 1)
    for i, a in enumerate(p):
        if a == 0:
            continue
        for j, b in enumerate(q):
            if b:
                out[i + j] ^= GF.mul(a, b)
    return out


def _poly_eval(poly: list[int], x: int) -> int:
    y = 0
    for coef in poly:
        y = GF.mul(y, x) ^ coef
    return y


def _generator() -> list[int]:
    """Monic generator with roots α^0 .. α^8. Highest degree first."""
    global _GEN
    if _GEN is None:
        g = [1]
        for i in range(N_PARITY):
            g = _poly_mul(g, [1, GF.pow(2, i)])
        if g[0] != 1 or len(g) != N_PARITY + 1:
            raise RuntimeError("unexpected RS generator")
        _GEN = g
    return _GEN


def _syndromes(codeword: list[int]) -> list[int]:
    return [_poly_eval(codeword, GF.pow(2, i)) for i in range(N_PARITY)]


def _solve(matrix: list[list[int]], rhs: list[int]) -> list[int] | None:
    """Gaussian elimination over GF(16). None when the rows are singular."""
    n = len(rhs)
    m = [matrix[i][:] + [rhs[i]] for i in range(n)]
    for col in range(n):
        pivot = next((row for row in range(col, n) if m[row][col] != 0), None)
        if pivot is None:
            return None
        m[col], m[pivot] = m[pivot], m[col]
        inv = GF.inv(m[col][col])
        m[col] = [GF.mul(v, inv) for v in m[col]]
        for row in range(n):
            if row == col or m[row][col] == 0:
                continue
            factor = m[row][col]
            m[row] = [m[row][c] ^ GF.mul(factor, m[col][c]) for c in range(n + 1)]
    return [m[i][n] for i in range(n)]


def rs_encode(data: list[int]) -> list[int]:
    """Systematic encoding. `data` is 6 nibbles; the result is 15 nibbles."""
    if len(data) != N_DATA:
        raise ValueError(f"RS data must be {N_DATA} nibbles, got {len(data)}")
    if any(v < 0 or v > 15 for v in data):
        raise ValueError("nibbles must be in 0..15")
    gen = _generator()
    out = list(data) + [0] * N_PARITY
    for i in range(N_DATA):
        coef = out[i]
        if coef == 0:
            continue
        for j in range(1, len(gen)):
            out[i + j] ^= GF.mul(gen[j], coef)
    out[:N_DATA] = list(data)
    return out


def rs_decode(received: list[int], max_errors: int = 4) -> tuple[list[int], int] | None:
    """Return `(corrected_codeword, symbol_errors)` or None.

    `max_errors` caps the search. Patterns heavier than that are reported
    as failures even when a heavier-but-still-correctable pattern exists.
    """
    if len(received) != N_SYMBOLS:
        raise ValueError(f"codeword must be {N_SYMBOLS} nibbles")
    if any(v < 0 or v > 15 for v in received):
        raise ValueError("nibbles must be in 0..15")
    limit = max(0, min(4, max_errors))
    synd = _syndromes(received)
    if all(s == 0 for s in synd):
        return list(received), 0

    # X_j = α^{14-j} is the monomial weight of codeword index j.
    locators = [GF.pow(2, N_SYMBOLS - 1 - j) for j in range(N_SYMBOLS)]
    for count in range(1, limit + 1):
        for positions in combinations(range(N_SYMBOLS), count):
            xs = [locators[j] for j in positions]
            matrix = [[GF.pow(x, i) for x in xs] for i in range(count)]
            values = _solve(matrix, synd[:count])
            if values is None or any(v == 0 for v in values):
                continue
            if count < N_PARITY:
                ok = True
                for i in range(count, N_PARITY):
                    acc = 0
                    for y, x in zip(values, xs):
                        acc ^= GF.mul(y, GF.pow(x, i))
                    if acc != synd[i]:
                        ok = False
                        break
                if not ok:
                    continue
            fixed = list(received)
            for pos, value in zip(positions, values):
                fixed[pos] ^= value
            if all(s == 0 for s in _syndromes(fixed)):
                return fixed, count
    return None
