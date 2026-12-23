"""Per-user Windows credential storage outside the application tree."""
import ctypes
import json
import os
import re
import uuid
from hashlib import sha256
from pathlib import Path

ENABLED = os.name == "nt" and bool(os.environ.get("LOCALAPPDATA"))


class _Blob(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("data", ctypes.c_void_p)]


def _crypt(data, entropy, *, decrypt=False):
    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    operation = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    free = ctypes.WinDLL("kernel32").LocalFree
    free.argtypes = [ctypes.c_void_p]
    free.restype = ctypes.c_void_p
    output = _Blob()
    buffers = [ctypes.create_string_buffer(value) for value in (data, entropy)]
    source, extra = [_Blob(len(b) - 1, ctypes.addressof(b)) for b in buffers]
    # CRYPTPROTECT_UI_FORBIDDEN, current user scope.
    if not operation(ctypes.byref(source), None, ctypes.byref(extra), None, None, 1, ctypes.byref(output)):
        raise OSError("Windows credential protection failed")
    try:
        return ctypes.string_at(output.data, output.size)
    finally:
        free(output.data)


def _location(namespace, ref):
    if not isinstance(ref, str) or not re.fullmatch("[a-f0-9]{32}", ref):
        raise ValueError("invalid credential reference")
    root = Path(os.environ["LOCALAPPDATA"]) / "NextTrainer" / "credentials"
    return root / sha256(namespace.encode()).hexdigest() / (ref + ".bin")


def store(namespace, credentials):
    ref = uuid.uuid4().hex
    path = _location(namespace, ref)
    payload = json.dumps(list(credentials.items())).encode()
    encrypted = _crypt(payload, (namespace + ref).encode())
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(encrypted)
        stream.flush()
        os.fsync(stream.fileno())
    return ref


def load(namespace, ref):
    path = _location(namespace, ref)
    payload = _crypt(path.read_bytes(), (namespace + ref).encode(), decrypt=True)
    return {tuple(address): secret for address, secret in json.loads(payload)}


def discard(namespace, ref):
    try:
        _location(namespace, ref).unlink(missing_ok=True)
    except (ValueError, OSError):
        pass
