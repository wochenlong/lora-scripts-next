"""Generate a GitHub Release patch from an exact earlier NextTrainer-core.zip."""
import gzip
import hashlib
from pathlib import Path
import struct
import sys
import zipfile


def spans(path, data):
    with zipfile.ZipFile(path) as archive:
        for entry in archive.infolist():
            pos = entry.header_offset
            name, extra = struct.unpack_from("<HH", data, pos + 26)
            start = pos + 30 + name + extra
            yield entry.filename, (start, entry.compress_size)


def build(base, target):
    old = base.read_bytes()
    new = target.read_bytes()
    index = dict(spans(base, old))
    digest = hashlib.sha256(old).hexdigest()
    output = target.with_name(f"NextTrainer-from-{digest}.gz")
    cursor = 0
    with gzip.open(output, "wb", compresslevel=5) as patch:
        patch.write(b"NTD1")
        for name, (start, size) in sorted(spans(target, new), key=lambda pair: pair[1]):
            offset, length = index.get(name, (0, -1))
            if size < 64 or length != size or old[offset:offset+size] != new[start:start+size]:
                continue
            patch.write(struct.pack("<ii", -1, start - cursor))
            patch.write(new[cursor:start])
            patch.write(struct.pack("<ii", offset, size))
            cursor = start + size
        patch.write(struct.pack("<ii", -1, len(new) - cursor))
        patch.write(new[cursor:])
    print(output, output.stat().st_size, "bytes")


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]))
