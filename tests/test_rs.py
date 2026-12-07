import random

from spectratag.rs import _syndromes, rs_decode, rs_encode


def test_clean_codeword_has_zero_syndromes():
    codeword = rs_encode([1, 2, 3, 4, 5, 6])
    assert _syndromes(codeword) == [0] * 9
    corrected, errors = rs_decode(codeword)
    assert corrected == codeword
    assert errors == 0


def test_corrects_up_to_four_symbol_errors():
    rng = random.Random(2026)
    for _ in range(25):
        data = [rng.randrange(16) for _ in range(6)]
        codeword = rs_encode(data)
        for count in range(5):
            damaged = codeword[:]
            for pos in rng.sample(range(15), count):
                damaged[pos] ^= rng.randrange(1, 16)
            got = rs_decode(damaged)
            assert got is not None
            assert got[0] == codeword
            assert got[1] == count


def test_five_errors_do_not_return_the_original():
    rng = random.Random(7)
    data = [rng.randrange(16) for _ in range(6)]
    codeword = rs_encode(data)
    damaged = codeword[:]
    for pos in range(5):
        damaged[pos] ^= 1
    got = rs_decode(damaged)
    assert got is None or got[0] != codeword
