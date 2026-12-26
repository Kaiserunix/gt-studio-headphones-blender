"""Validate PNG boundaries and CRCs, removing text without re-encoding pixels."""
from pathlib import Path
import struct
import zlib

SIGNATURE = b"\x89PNG\r\n\x1a\n"
TEXT = {b"tEXt", b"iTXt", b"zTXt"}


def chunks(blob):
    if not blob.startswith(SIGNATURE):
        raise ValueError("Invalid PNG signature")
    start = len(SIGNATURE)
    first = True
    while start + 12 <= len(blob):
        n, kind = struct.unpack_from(">I4s", blob, start)
        stop = start + n + 12
        if stop > len(blob) or (first and (kind != b"IHDR" or n != 13)):
            raise ValueError("Malformed PNG chunk")
        if zlib.crc32(blob[start+4:stop-4]) != struct.unpack_from(">I", blob, stop-4)[0]:
            raise ValueError("PNG CRC mismatch")
        first = False
        yield kind, blob[start:stop]
        start = stop
        if kind == b"IEND":
            if n or stop != len(blob):
                raise ValueError("Invalid PNG end")
            return
    raise ValueError("Truncated PNG")


def clean_png(blob):
    return SIGNATURE + b"".join(block for kind, block in chunks(blob) if kind not in TEXT)


def strip_png(path):
    path = Path(path)
    original = path.read_bytes()
    clean = clean_png(original)
    if clean != original:
        temp = path.with_suffix(".png.tmp")
        with temp.open("xb") as target:
            target.write(clean)
        temp.replace(path)
    if any(kind in TEXT for kind, _ in chunks(path.read_bytes())):
        raise ValueError("Retained PNG text")
