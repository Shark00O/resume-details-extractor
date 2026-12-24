"""Encryption of everything the app stores.

A random 256-bit data key encrypts each record with AES-256-GCM. The data key itself is wrapped by Windows DPAPI for the signed-in user.
With an app passcode, the data key is first encrypted under a key derived from the passcode with Argon2id, then wrapped by DPAPI as well,
so both the Windows sign-in and the passcode are needed.
"""
from __future__ import annotations

import base64
import ctypes
import json
import os
import secrets
from ctypes import wintypes as w
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id

ARGON = {"iterations": 3, "lanes": 4, "memory_cost": 128 * 1024}  # 128 MB, about a third of a second
MIN_PASSCODE = 6


class VaultError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class _Blob(ctypes.Structure):
    _fields_ = [("n", w.DWORD), ("p", ctypes.POINTER(ctypes.c_char))]


_crypt = ctypes.WinDLL("crypt32", use_last_error=True)
_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_k32.LocalFree.argtypes = [w.LPVOID]
for _f in (_crypt.CryptProtectData, _crypt.CryptUnprotectData):
    _f.argtypes = [w.LPVOID, w.LPVOID, w.LPVOID, w.LPVOID, w.LPVOID, w.DWORD, w.LPVOID]
    _f.restype = w.BOOL
_ENTROPY = b"ResumeDetailsExtractor/data-key/1"


def _dpapi(fn, data: bytes) -> bytes:
    src = ctypes.create_string_buffer(data, len(data))
    ent = ctypes.create_string_buffer(_ENTROPY, len(_ENTROPY))
    a, e, out = _Blob(len(data), ctypes.cast(src, ctypes.POINTER(ctypes.c_char))), _Blob(len(_ENTROPY), ctypes.cast(ent, ctypes.POINTER(ctypes.c_char))), _Blob()
    if not fn(ctypes.byref(a), None, ctypes.byref(e), None, None, 1, ctypes.byref(out)):
        raise VaultError("windows_key")
    try:
        return ctypes.string_at(out.p, out.n)
    finally:
        ctypes.memset(out.p, 0, out.n)
        _k32.LocalFree(out.p)
        ctypes.memset(src, 0, len(data))


def protect(data: bytes) -> bytes:
    return _dpapi(_crypt.CryptProtectData, data)


def unprotect(data: bytes) -> bytes:
    return _dpapi(_crypt.CryptUnprotectData, data)


def _derive(passcode: str, salt: bytes, p: dict) -> bytes:
    return Argon2id(salt=salt, length=32, iterations=p["iterations"], lanes=p["lanes"], memory_cost=p["memory_cost"]).derive(passcode.encode("utf-8"))


def _shred(p: Path) -> None:
    """Overwrite, then delete. On an SSD the old blocks may survive for a while; what they hold is still wrapped by Windows."""
    try:
        with open(p, "r+b") as f:
            f.write(secrets.token_bytes(p.stat().st_size))
            f.flush()
            os.fsync(f.fileno())
        p.unlink()
    except FileNotFoundError:
        pass


class Vault:
    def __init__(self, folder: Path):
        self.path = folder / "key.bin"
        self._key: bytearray | None = None

    # -- state ----------------------------------------------------------------------------------
    @property
    def unlocked(self) -> bool:
        return self._key is not None

    def exists(self) -> bool:
        return self.path.exists() or self.path.with_suffix(".old").exists()

    def has_passcode(self) -> bool:
        return self.exists() and self._read()["mode"] == "passcode"

    def _read(self) -> dict:
        old = self.path.with_suffix(".old")
        if not self.path.exists() and old.exists():  # power was lost in the middle of a change
            os.replace(old, self.path)
        try:
            d = json.loads(self.path.read_bytes())
            if d["v"] != 1 or d["mode"] not in ("windows", "passcode"):
                raise ValueError
            return d
        except (OSError, ValueError, KeyError, TypeError):
            raise VaultError("key_damaged") from None

    def _write(self, d: dict) -> None:
        tmp = self.path.with_suffix(".new")
        with open(tmp, "wb") as f:
            f.write(json.dumps(d).encode())
            f.flush()
            os.fsync(f.fileno())
        old = self.path.with_suffix(".old")
        if self.path.exists():
            os.replace(self.path, old)
        os.replace(tmp, self.path)
        _shred(old)  # otherwise a key file from before the passcode could be recovered from the disk

    # -- opening and closing --------------------------------------------------------------------
    def create(self) -> None:
        if self.exists():
            raise VaultError("key_exists")
        self._key = bytearray(secrets.token_bytes(32))
        self._save(None)

    def unlock(self, passcode: str | None = None) -> bool:
        """False means a wrong passcode. Raises VaultError if Windows refuses the key (other user, other PC, damaged file)."""
        d = self._read()
        blob = unprotect(base64.b64decode(d["blob"]))
        if d["mode"] == "passcode":
            if passcode is None:
                return False
            kek = _derive(passcode, base64.b64decode(d["salt"]), d["argon"])
            try:
                blob = AESGCM(kek).decrypt(blob[:12], blob[12:], b"data-key")
            except InvalidTag:
                return False
        if len(blob) != 32:
            raise VaultError("key_damaged")
        self._key = bytearray(blob)
        return True

    def lock(self) -> None:
        """Best effort: Python may keep other copies in memory until they are reused."""
        if self._key is not None:
            for i in range(len(self._key)):
                self._key[i] = 0
        self._key = None

    def _save(self, passcode: str | None) -> None:
        key = bytes(self._need())
        if passcode is None:
            self._write({"v": 1, "mode": "windows", "blob": base64.b64encode(protect(key)).decode()})
            return
        salt, nonce = secrets.token_bytes(16), secrets.token_bytes(12)
        inner = nonce + AESGCM(_derive(passcode, salt, ARGON)).encrypt(nonce, key, b"data-key")
        self._write({"v": 1, "mode": "passcode", "salt": base64.b64encode(salt).decode(), "argon": ARGON, "blob": base64.b64encode(protect(inner)).decode()})

    def set_passcode(self, passcode: str) -> None:
        if len(passcode) < MIN_PASSCODE:
            raise VaultError("passcode_short")
        self._save(passcode)

    def remove_passcode(self) -> None:
        self._save(None)

    def check(self, passcode: str) -> bool:
        other = Vault(self.path.parent)
        ok = other.unlock(passcode)
        other.lock()
        return ok

    def destroy(self) -> None:
        """Without the key the stored data can never be read again, even if a copy of the files survives."""
        self.lock()
        for ext in (".bin", ".new", ".old"):
            _shred(self.path.with_suffix(ext))

    # -- records --------------------------------------------------------------------------------
    def _need(self) -> bytearray:
        if self._key is None:
            raise VaultError("locked")
        return self._key

    def seal(self, data: bytes, where: str) -> bytes:
        """`where` ties the record to its place, so records cannot be swapped around in the database."""
        nonce = secrets.token_bytes(12)
        return nonce + AESGCM(bytes(self._need())).encrypt(nonce, data, where.encode())

    def open(self, blob: bytes, where: str) -> bytes:
        try:
            return AESGCM(bytes(self._need())).decrypt(blob[:12], blob[12:], where.encode())
        except InvalidTag:
            raise VaultError("data_damaged") from None
