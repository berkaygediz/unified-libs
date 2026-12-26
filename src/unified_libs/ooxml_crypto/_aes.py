# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Berkay Gediz and unified-libs contributors

"""Pure-Python FIPS-197 AES (128/192/256) and Blowfish ciphers with a pluggable protocol.

The implementation relies solely on the Python standard library so ``unified-libs``
keeps ``dependencies = []`` on every platform (Windows, Linux, macOS, Android).
Callers with a native/C accelerator may pass any object implementing :class:`AesCipher`.
"""

from __future__ import annotations

import struct
from typing import Final, Protocol, runtime_checkable

__all__ = [
    "AesCipher",
    "PurePythonAesCipher",
    "blowfish_cfb_decrypt",
    "blowfish_cfb_encrypt",
    "default_aes_cipher",
]

_AES_BLOCK_SIZE: Final = 16
_BLOWFISH_BLOCK_SIZE: Final = 8


@runtime_checkable
class AesCipher(Protocol):
    """Pluggable AES block cipher interface (CBC, ECB, CFB-128)."""

    def encrypt_cbc(self, key: bytes, iv: bytes, plaintext: bytes) -> bytes: ...

    def decrypt_cbc(self, key: bytes, iv: bytes, ciphertext: bytes) -> bytes: ...

    def encrypt_ecb(self, key: bytes, plaintext: bytes) -> bytes: ...

    def decrypt_ecb(self, key: bytes, ciphertext: bytes) -> bytes: ...

    def encrypt_cfb(self, key: bytes, iv: bytes, plaintext: bytes) -> bytes: ...

    def decrypt_cfb(self, key: bytes, iv: bytes, ciphertext: bytes) -> bytes: ...


# ---------------------------------------------------------------------------
# FIPS-197 AES tables (derived algebraically from GF(2^8) / 0x11B at import)


def _gf_mul(a: int, b: int) -> int:
    result = 0
    for _ in range(8):
        if b & 1:
            result ^= a
        hi = a & 0x80
        a = (a << 1) & 0xFF
        if hi:
            a ^= 0x1B
        b >>= 1
    return result


def _build_aes_tables() -> tuple[
    tuple[int, ...],
    tuple[int, ...],
    tuple[int, ...],
    tuple[int, ...],
    tuple[int, ...],
    tuple[int, ...],
    tuple[int, ...],
    tuple[int, ...],
    tuple[int, ...],
    tuple[int, ...],
    tuple[int, ...],
]:
    # Multiplicative inverse in GF(2^8) via generator 3.
    exp = [0] * 512
    log = [0] * 256
    x = 1
    for i in range(255):
        exp[i] = x
        log[x] = i
        x = _gf_mul(x, 3)
    for i in range(255, 512):
        exp[i] = exp[i - 255]

    sbox = [0] * 256
    inv_sbox = [0] * 256
    for i in range(256):
        inv = 0 if i == 0 else exp[255 - log[i]]
        s = (
            inv
            ^ ((inv << 1) | (inv >> 7))
            ^ ((inv << 2) | (inv >> 6))
            ^ ((inv << 3) | (inv >> 5))
            ^ ((inv << 4) | (inv >> 4))
            ^ 0x63
        ) & 0xFF
        sbox[i] = s
        inv_sbox[s] = i

    te0 = [0] * 256
    te1 = [0] * 256
    te2 = [0] * 256
    te3 = [0] * 256
    td0 = [0] * 256
    td1 = [0] * 256
    td2 = [0] * 256
    td3 = [0] * 256

    for i in range(256):
        s = sbox[i]
        s2 = _gf_mul(s, 2)
        s3 = s2 ^ s
        w = (s2 << 24) | (s << 16) | (s << 8) | s3
        te0[i] = w
        te1[i] = ((w >> 8) | (w << 24)) & 0xFFFFFFFF
        te2[i] = ((w >> 16) | (w << 16)) & 0xFFFFFFFF
        te3[i] = ((w >> 24) | (w << 8)) & 0xFFFFFFFF

        si = inv_sbox[i]
        wi = (
            (_gf_mul(si, 0x0E) << 24)
            | (_gf_mul(si, 0x09) << 16)
            | (_gf_mul(si, 0x0D) << 8)
            | _gf_mul(si, 0x0B)
        )
        td0[i] = wi
        td1[i] = ((wi >> 8) | (wi << 24)) & 0xFFFFFFFF
        td2[i] = ((wi >> 16) | (wi << 16)) & 0xFFFFFFFF
        td3[i] = ((wi >> 24) | (wi << 8)) & 0xFFFFFFFF

    rcon: list[int] = []
    rc = 1
    for _ in range(10):
        rcon.append(rc << 24)
        rc = _gf_mul(rc, 2)

    return (
        tuple(sbox),
        tuple(inv_sbox),
        tuple(te0),
        tuple(te1),
        tuple(te2),
        tuple(te3),
        tuple(td0),
        tuple(td1),
        tuple(td2),
        tuple(td3),
        tuple(rcon),
    )


(
    _SBOX,
    _INV_SBOX,
    _TE0,
    _TE1,
    _TE2,
    _TE3,
    _TD0,
    _TD1,
    _TD2,
    _TD3,
    _RCON,
) = _build_aes_tables()


def _sub_word(word: int) -> int:
    sbox = _SBOX
    return (
        (sbox[(word >> 24) & 0xFF] << 24)
        | (sbox[(word >> 16) & 0xFF] << 16)
        | (sbox[(word >> 8) & 0xFF] << 8)
        | sbox[word & 0xFF]
    )


def _expand_encrypt_key(key: bytes) -> tuple[int, ...]:
    key_len = len(key)
    if key_len not in (16, 24, 32):
        raise ValueError(f"AES key must be 16, 24, or 32 bytes (got {key_len}).")
    nk = key_len // 4
    nr = nk + 6
    total_words = 4 * (nr + 1)
    w = list(struct.unpack(f">{nk}I", key))
    rcon = _RCON
    for i in range(nk, total_words):
        temp = w[i - 1]
        if i % nk == 0:
            rot = ((temp << 8) | (temp >> 24)) & 0xFFFFFFFF
            temp = _sub_word(rot) ^ rcon[(i // nk) - 1]
        elif nk > 6 and i % nk == 4:
            temp = _sub_word(temp)
        w.append(w[i - nk] ^ temp)
    return tuple(w)


def _expand_decrypt_key(enc_words: tuple[int, ...]) -> tuple[int, ...]:
    total = len(enc_words)
    nr = (total // 4) - 1
    dec = [0] * total
    # First and last round keys stay in direct order (reversed by round).
    for j in range(4):
        dec[j] = enc_words[4 * nr + j]
        dec[4 * nr + j] = enc_words[j]
    # Middle round keys get InvMixColumns via Td(Sbox(byte)).
    sbox = _SBOX
    td0, td1, td2, td3 = _TD0, _TD1, _TD2, _TD3
    for r in range(1, nr):
        src = 4 * (nr - r)
        dst = 4 * r
        for j in range(4):
            word = enc_words[src + j]
            dec[dst + j] = (
                td0[sbox[(word >> 24) & 0xFF]]
                ^ td1[sbox[(word >> 16) & 0xFF]]
                ^ td2[sbox[(word >> 8) & 0xFF]]
                ^ td3[sbox[word & 0xFF]]
            )
    return tuple(dec)


def _aes_encrypt_block(
    s0: int, s1: int, s2: int, s3: int, rk: tuple[int, ...]
) -> tuple[int, int, int, int]:
    te0, te1, te2, te3 = _TE0, _TE1, _TE2, _TE3
    sbox = _SBOX
    nr = (len(rk) // 4) - 1
    s0 ^= rk[0]
    s1 ^= rk[1]
    s2 ^= rk[2]
    s3 ^= rk[3]
    idx = 4
    for _ in range(nr - 1):
        t0 = (
            te0[(s0 >> 24) & 0xFF]
            ^ te1[(s1 >> 16) & 0xFF]
            ^ te2[(s2 >> 8) & 0xFF]
            ^ te3[s3 & 0xFF]
            ^ rk[idx]
        )
        t1 = (
            te0[(s1 >> 24) & 0xFF]
            ^ te1[(s2 >> 16) & 0xFF]
            ^ te2[(s3 >> 8) & 0xFF]
            ^ te3[s0 & 0xFF]
            ^ rk[idx + 1]
        )
        t2 = (
            te0[(s2 >> 24) & 0xFF]
            ^ te1[(s3 >> 16) & 0xFF]
            ^ te2[(s0 >> 8) & 0xFF]
            ^ te3[s1 & 0xFF]
            ^ rk[idx + 2]
        )
        t3 = (
            te0[(s3 >> 24) & 0xFF]
            ^ te1[(s0 >> 16) & 0xFF]
            ^ te2[(s1 >> 8) & 0xFF]
            ^ te3[s2 & 0xFF]
            ^ rk[idx + 3]
        )
        s0, s1, s2, s3 = t0, t1, t2, t3
        idx += 4
    o0 = (
        (sbox[(s0 >> 24) & 0xFF] << 24)
        | (sbox[(s1 >> 16) & 0xFF] << 16)
        | (sbox[(s2 >> 8) & 0xFF] << 8)
        | sbox[s3 & 0xFF]
    ) ^ rk[idx]
    o1 = (
        (sbox[(s1 >> 24) & 0xFF] << 24)
        | (sbox[(s2 >> 16) & 0xFF] << 16)
        | (sbox[(s3 >> 8) & 0xFF] << 8)
        | sbox[s0 & 0xFF]
    ) ^ rk[idx + 1]
    o2 = (
        (sbox[(s2 >> 24) & 0xFF] << 24)
        | (sbox[(s3 >> 16) & 0xFF] << 16)
        | (sbox[(s0 >> 8) & 0xFF] << 8)
        | sbox[s1 & 0xFF]
    ) ^ rk[idx + 2]
    o3 = (
        (sbox[(s3 >> 24) & 0xFF] << 24)
        | (sbox[(s0 >> 16) & 0xFF] << 16)
        | (sbox[(s1 >> 8) & 0xFF] << 8)
        | sbox[s2 & 0xFF]
    ) ^ rk[idx + 3]
    return o0, o1, o2, o3


def _aes_decrypt_block(
    s0: int, s1: int, s2: int, s3: int, rk: tuple[int, ...]
) -> tuple[int, int, int, int]:
    td0, td1, td2, td3 = _TD0, _TD1, _TD2, _TD3
    inv = _INV_SBOX
    nr = (len(rk) // 4) - 1
    s0 ^= rk[0]
    s1 ^= rk[1]
    s2 ^= rk[2]
    s3 ^= rk[3]
    idx = 4
    for _ in range(nr - 1):
        t0 = (
            td0[(s0 >> 24) & 0xFF]
            ^ td1[(s3 >> 16) & 0xFF]
            ^ td2[(s2 >> 8) & 0xFF]
            ^ td3[s1 & 0xFF]
            ^ rk[idx]
        )
        t1 = (
            td0[(s1 >> 24) & 0xFF]
            ^ td1[(s0 >> 16) & 0xFF]
            ^ td2[(s3 >> 8) & 0xFF]
            ^ td3[s2 & 0xFF]
            ^ rk[idx + 1]
        )
        t2 = (
            td0[(s2 >> 24) & 0xFF]
            ^ td1[(s1 >> 16) & 0xFF]
            ^ td2[(s0 >> 8) & 0xFF]
            ^ td3[s3 & 0xFF]
            ^ rk[idx + 2]
        )
        t3 = (
            td0[(s3 >> 24) & 0xFF]
            ^ td1[(s2 >> 16) & 0xFF]
            ^ td2[(s1 >> 8) & 0xFF]
            ^ td3[s0 & 0xFF]
            ^ rk[idx + 3]
        )
        s0, s1, s2, s3 = t0, t1, t2, t3
        idx += 4
    o0 = (
        (inv[(s0 >> 24) & 0xFF] << 24)
        | (inv[(s3 >> 16) & 0xFF] << 16)
        | (inv[(s2 >> 8) & 0xFF] << 8)
        | inv[s1 & 0xFF]
    ) ^ rk[idx]
    o1 = (
        (inv[(s1 >> 24) & 0xFF] << 24)
        | (inv[(s0 >> 16) & 0xFF] << 16)
        | (inv[(s3 >> 8) & 0xFF] << 8)
        | inv[s2 & 0xFF]
    ) ^ rk[idx + 1]
    o2 = (
        (inv[(s2 >> 24) & 0xFF] << 24)
        | (inv[(s1 >> 16) & 0xFF] << 16)
        | (inv[(s0 >> 8) & 0xFF] << 8)
        | inv[s3 & 0xFF]
    ) ^ rk[idx + 2]
    o3 = (
        (inv[(s3 >> 24) & 0xFF] << 24)
        | (inv[(s2 >> 16) & 0xFF] << 16)
        | (inv[(s1 >> 8) & 0xFF] << 8)
        | inv[s0 & 0xFF]
    ) ^ rk[idx + 3]
    return o0, o1, o2, o3


_PACK4I: Final = struct.Struct(">4I")


class PurePythonAesCipher:
    """Stateless pure-Python FIPS-197 AES-128/192/256 cipher."""

    __slots__ = ()

    def encrypt_ecb(self, key: bytes, plaintext: bytes) -> bytes:
        if len(plaintext) % _AES_BLOCK_SIZE != 0:
            raise ValueError("AES-ECB plaintext length must be a multiple of 16 bytes.")
        if not plaintext:
            return b""
        rk = _expand_encrypt_key(key)
        out = bytearray(len(plaintext))
        unpack = _PACK4I.unpack_from
        pack = _PACK4I.pack_into
        enc = _aes_encrypt_block
        for offset in range(0, len(plaintext), _AES_BLOCK_SIZE):
            s0, s1, s2, s3 = unpack(plaintext, offset)
            o0, o1, o2, o3 = enc(s0, s1, s2, s3, rk)
            pack(out, offset, o0, o1, o2, o3)
        return bytes(out)

    def decrypt_ecb(self, key: bytes, ciphertext: bytes) -> bytes:
        if len(ciphertext) % _AES_BLOCK_SIZE != 0:
            raise ValueError("AES-ECB ciphertext length must be a multiple of 16 bytes.")
        if not ciphertext:
            return b""
        rk = _expand_decrypt_key(_expand_encrypt_key(key))
        out = bytearray(len(ciphertext))
        unpack = _PACK4I.unpack_from
        pack = _PACK4I.pack_into
        dec = _aes_decrypt_block
        for offset in range(0, len(ciphertext), _AES_BLOCK_SIZE):
            s0, s1, s2, s3 = unpack(ciphertext, offset)
            o0, o1, o2, o3 = dec(s0, s1, s2, s3, rk)
            pack(out, offset, o0, o1, o2, o3)
        return bytes(out)

    def encrypt_cbc(self, key: bytes, iv: bytes, plaintext: bytes) -> bytes:
        if len(iv) != _AES_BLOCK_SIZE:
            raise ValueError(f"AES-CBC IV must be 16 bytes (got {len(iv)}).")
        if len(plaintext) % _AES_BLOCK_SIZE != 0:
            raise ValueError("AES-CBC plaintext length must be a multiple of 16 bytes.")
        if not plaintext:
            return b""
        rk = _expand_encrypt_key(key)
        c0, c1, c2, c3 = _PACK4I.unpack(iv)
        out = bytearray(len(plaintext))
        unpack = _PACK4I.unpack_from
        pack = _PACK4I.pack_into
        enc = _aes_encrypt_block
        for offset in range(0, len(plaintext), _AES_BLOCK_SIZE):
            p0, p1, p2, p3 = unpack(plaintext, offset)
            c0, c1, c2, c3 = enc(p0 ^ c0, p1 ^ c1, p2 ^ c2, p3 ^ c3, rk)
            pack(out, offset, c0, c1, c2, c3)
        return bytes(out)

    def decrypt_cbc(self, key: bytes, iv: bytes, ciphertext: bytes) -> bytes:
        if len(iv) != _AES_BLOCK_SIZE:
            raise ValueError(f"AES-CBC IV must be 16 bytes (got {len(iv)}).")
        if len(ciphertext) % _AES_BLOCK_SIZE != 0:
            raise ValueError("AES-CBC ciphertext length must be a multiple of 16 bytes.")
        if not ciphertext:
            return b""
        rk = _expand_decrypt_key(_expand_encrypt_key(key))
        prev0, prev1, prev2, prev3 = _PACK4I.unpack(iv)
        out = bytearray(len(ciphertext))
        unpack = _PACK4I.unpack_from
        pack = _PACK4I.pack_into
        dec = _aes_decrypt_block
        for offset in range(0, len(ciphertext), _AES_BLOCK_SIZE):
            c0, c1, c2, c3 = unpack(ciphertext, offset)
            o0, o1, o2, o3 = dec(c0, c1, c2, c3, rk)
            pack(out, offset, o0 ^ prev0, o1 ^ prev1, o2 ^ prev2, o3 ^ prev3)
            prev0, prev1, prev2, prev3 = c0, c1, c2, c3
        return bytes(out)

    def encrypt_cfb(self, key: bytes, iv: bytes, plaintext: bytes) -> bytes:
        if len(iv) != _AES_BLOCK_SIZE:
            raise ValueError(f"AES-CFB IV must be 16 bytes (got {len(iv)}).")
        if not plaintext:
            return b""
        rk = _expand_encrypt_key(key)
        f0, f1, f2, f3 = _PACK4I.unpack(iv)
        out = bytearray(len(plaintext))
        unpack = _PACK4I.unpack_from
        pack = _PACK4I.pack_into
        enc = _aes_encrypt_block
        full_len = (len(plaintext) // _AES_BLOCK_SIZE) * _AES_BLOCK_SIZE
        for offset in range(0, full_len, _AES_BLOCK_SIZE):
            k0, k1, k2, k3 = enc(f0, f1, f2, f3, rk)
            p0, p1, p2, p3 = unpack(plaintext, offset)
            f0, f1, f2, f3 = p0 ^ k0, p1 ^ k1, p2 ^ k2, p3 ^ k3
            pack(out, offset, f0, f1, f2, f3)
        rem = len(plaintext) - full_len
        if rem:
            k0, k1, k2, k3 = enc(f0, f1, f2, f3, rk)
            ks = _PACK4I.pack(k0, k1, k2, k3)
            for i in range(rem):
                out[full_len + i] = plaintext[full_len + i] ^ ks[i]
        return bytes(out)

    def decrypt_cfb(self, key: bytes, iv: bytes, ciphertext: bytes) -> bytes:
        if len(iv) != _AES_BLOCK_SIZE:
            raise ValueError(f"AES-CFB IV must be 16 bytes (got {len(iv)}).")
        if not ciphertext:
            return b""
        rk = _expand_encrypt_key(key)
        f0, f1, f2, f3 = _PACK4I.unpack(iv)
        out = bytearray(len(ciphertext))
        unpack = _PACK4I.unpack_from
        pack = _PACK4I.pack_into
        enc = _aes_encrypt_block
        full_len = (len(ciphertext) // _AES_BLOCK_SIZE) * _AES_BLOCK_SIZE
        for offset in range(0, full_len, _AES_BLOCK_SIZE):
            k0, k1, k2, k3 = enc(f0, f1, f2, f3, rk)
            c0, c1, c2, c3 = unpack(ciphertext, offset)
            pack(out, offset, c0 ^ k0, c1 ^ k1, c2 ^ k2, c3 ^ k3)
            f0, f1, f2, f3 = c0, c1, c2, c3
        rem = len(ciphertext) - full_len
        if rem:
            k0, k1, k2, k3 = enc(f0, f1, f2, f3, rk)
            ks = _PACK4I.pack(k0, k1, k2, k3)
            for i in range(rem):
                out[full_len + i] = ciphertext[full_len + i] ^ ks[i]
        return bytes(out)


_DEFAULT_AES_CIPHER: Final = PurePythonAesCipher()


def default_aes_cipher() -> AesCipher:
    """Return the default stateless pure-Python AES cipher instance."""
    return _DEFAULT_AES_CIPHER


# ---------------------------------------------------------------------------
# Pure-Python Blowfish CFB-64 (legacy OpenDocument 1.1/1.2 manifest cipher)

_BLOWFISH_INIT: tuple[tuple[int, ...], tuple[tuple[int, ...], ...]] | None = None


def _pi_fractional_words(word_count: int) -> tuple[int, ...]:
    """Compute the first ``word_count`` 32-bit words of the fractional part of pi.

    Uses Machin's integer formula ``pi/4 = 4*atan(1/5) - atan(1/239)`` in binary
    fixed-point arithmetic so Blowfish's standard P-array and S-boxes are derived
    without embedding a 4 KB literal table.
    """
    total_bits = word_count * 32
    guard_bits = 64
    scale = 1 << (total_bits + guard_bits)

    def _atan_inv(inv_x: int) -> int:
        inv_x2 = inv_x * inv_x
        term = scale // inv_x
        total = term
        sign = -1
        denom = 3
        while term:
            term //= inv_x2
            delta = term // denom
            if delta == 0:
                break
            total += sign * delta
            sign = -sign
            denom += 2
        return total

    pi_fixed = 4 * (4 * _atan_inv(5) - _atan_inv(239))
    frac = (pi_fixed - (3 * scale)) >> guard_bits
    words = [0] * word_count
    for i in range(word_count - 1, -1, -1):
        words[i] = frac & 0xFFFFFFFF
        frac >>= 32
    return tuple(words)


def _blowfish_base_tables() -> tuple[tuple[int, ...], tuple[tuple[int, ...], ...]]:
    global _BLOWFISH_INIT
    if _BLOWFISH_INIT is None:
        # 18 P-array words + 4 * 256 S-box words = 1042 words.
        words = _pi_fractional_words(18 + 4 * 256)
        p = words[:18]
        s0 = words[18 : 18 + 256]
        s1 = words[18 + 256 : 18 + 512]
        s2 = words[18 + 512 : 18 + 768]
        s3 = words[18 + 768 : 18 + 1024]
        _BLOWFISH_INIT = (p, (s0, s1, s2, s3))
    return _BLOWFISH_INIT


def _blowfish_encrypt_block(
    xl: int,
    xr: int,
    p: list[int],
    s0: list[int],
    s1: list[int],
    s2: list[int],
    s3: list[int],
) -> tuple[int, int]:
    for i in range(16):
        xl ^= p[i]
        a = (xl >> 24) & 0xFF
        b = (xl >> 16) & 0xFF
        c = (xl >> 8) & 0xFF
        d = xl & 0xFF
        f = (((s0[a] + s1[b]) & 0xFFFFFFFF) ^ s2[c]) + s3[d]
        xr ^= f & 0xFFFFFFFF
        xl, xr = xr, xl
    xl, xr = xr, xl
    xr ^= p[16]
    xl ^= p[17]
    return xl, xr


def _blowfish_expand_key(
    key: bytes,
) -> tuple[list[int], list[int], list[int], list[int], list[int]]:
    if not (1 <= len(key) <= 56):
        raise ValueError(f"Blowfish key must be 1..56 bytes (got {len(key)}).")
    base_p, base_s = _blowfish_base_tables()
    p = list(base_p)
    s0, s1, s2, s3 = list(base_s[0]), list(base_s[1]), list(base_s[2]), list(base_s[3])
    key_len = len(key)
    k_idx = 0
    for i in range(18):
        word = 0
        for _ in range(4):
            word = (word << 8) | key[k_idx]
            k_idx = (k_idx + 1) % key_len
        p[i] ^= word

    xl = 0
    xr = 0
    for i in range(0, 18, 2):
        xl, xr = _blowfish_encrypt_block(xl, xr, p, s0, s1, s2, s3)
        p[i], p[i + 1] = xl, xr
    for box in (s0, s1, s2, s3):
        for i in range(0, 256, 2):
            xl, xr = _blowfish_encrypt_block(xl, xr, p, s0, s1, s2, s3)
            box[i], box[i + 1] = xl, xr
    return p, s0, s1, s2, s3


_PACK2I: Final = struct.Struct(">2I")


def blowfish_cfb_encrypt(key: bytes, iv: bytes, plaintext: bytes) -> bytes:
    """Encrypt ``plaintext`` with Blowfish in 64-bit CFB mode."""
    if len(iv) != _BLOWFISH_BLOCK_SIZE:
        raise ValueError(f"Blowfish CFB IV must be 8 bytes (got {len(iv)}).")
    if not plaintext:
        return b""
    p, s0, s1, s2, s3 = _blowfish_expand_key(key)
    fl, fr = _PACK2I.unpack(iv)
    out = bytearray(len(plaintext))
    unpack = _PACK2I.unpack_from
    pack = _PACK2I.pack_into
    full_len = (len(plaintext) // _BLOWFISH_BLOCK_SIZE) * _BLOWFISH_BLOCK_SIZE
    for offset in range(0, full_len, _BLOWFISH_BLOCK_SIZE):
        kl, kr = _blowfish_encrypt_block(fl, fr, p, s0, s1, s2, s3)
        pl, pr = unpack(plaintext, offset)
        fl, fr = pl ^ kl, pr ^ kr
        pack(out, offset, fl, fr)
    rem = len(plaintext) - full_len
    if rem:
        kl, kr = _blowfish_encrypt_block(fl, fr, p, s0, s1, s2, s3)
        ks = _PACK2I.pack(kl, kr)
        for i in range(rem):
            out[full_len + i] = plaintext[full_len + i] ^ ks[i]
    return bytes(out)


def blowfish_cfb_decrypt(key: bytes, iv: bytes, ciphertext: bytes) -> bytes:
    """Decrypt ``ciphertext`` with Blowfish in 64-bit CFB mode."""
    if len(iv) != _BLOWFISH_BLOCK_SIZE:
        raise ValueError(f"Blowfish CFB IV must be 8 bytes (got {len(iv)}).")
    if not ciphertext:
        return b""
    p, s0, s1, s2, s3 = _blowfish_expand_key(key)
    fl, fr = _PACK2I.unpack(iv)
    out = bytearray(len(ciphertext))
    unpack = _PACK2I.unpack_from
    pack = _PACK2I.pack_into
    full_len = (len(ciphertext) // _BLOWFISH_BLOCK_SIZE) * _BLOWFISH_BLOCK_SIZE
    for offset in range(0, full_len, _BLOWFISH_BLOCK_SIZE):
        kl, kr = _blowfish_encrypt_block(fl, fr, p, s0, s1, s2, s3)
        cl, cr = unpack(ciphertext, offset)
        pack(out, offset, cl ^ kl, cr ^ kr)
        fl, fr = cl, cr
    rem = len(ciphertext) - full_len
    if rem:
        kl, kr = _blowfish_encrypt_block(fl, fr, p, s0, s1, s2, s3)
        ks = _PACK2I.pack(kl, kr)
        for i in range(rem):
            out[full_len + i] = ciphertext[full_len + i] ^ ks[i]
    return bytes(out)
