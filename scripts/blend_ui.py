"""Inspect raw browser fields, including the bytes after the first NUL.

The delivery and builder use uncompressed Blender 4.5 files so no external
decoder is needed for the privacy check. Reject unknown layouts explicitly.
"""
from pathlib import Path
import struct


def browser_fields(data):
    if not data.startswith(b"BLENDER-v405"):
        raise ValueError("Privacy audit requires uncompressed Blender 4.5 (64-bit LE)")
    pos = 12
    blocks = []
    dna = None
    while pos < len(data):
        code, size, _, index, count = struct.unpack_from("<4sIQII", data, pos)
        pos += 24
        if pos + size > len(data):
            raise ValueError("Truncated Blender block")
        if code == b"DNA1":
            dna = data[pos:pos+size]
        elif code == b"DATA":
            blocks.append((index, pos, size, count))
        elif code == b"ENDB":
            break
        pos += size
    if not dna or pos != len(data) or code != b"ENDB" or not dna.startswith(b"SDNANAME"):
        raise ValueError("Invalid file structure")

    def strings(tag):
        start = dna.index(tag) + 4
        n, = struct.unpack_from("<I", dna, start)
        return dna[start+4:].split(b"\0", n)[:n]

    names = strings(b"NAME")
    types = strings(b"TYPE")
    lengths = struct.unpack_from(f"<{len(types)}H", dna, dna.index(b"TLEN")+4)
    pos = dna.index(b"STRC") + 4
    n, = struct.unpack_from("<I", dna, pos)
    pos += 4
    layouts = {}
    for i in range(n):
        t, fields = struct.unpack_from("<HH", dna, pos)
        pos += 4
        if types[t] in (b"FileSelectParams", b"FileAssetSelectParams"):
            props = [(types[a], names[b]) for a, b in
                     struct.iter_unpack("<HH", dna[pos:pos+fields*4])]
            if types[t] == b"FileSelectParams":
                if props[:4] != [(b"char", p) for p in
                                 (b"title[96]", b"dir[1090]", b"file[256]", b"renamefile[256]")]:
                    raise ValueError("Unexpected file browser fields")
            elif props[0] != (b"FileSelectParams", b"base_params"):
                raise ValueError("Unexpected asset browser fields")
            layouts[i] = lengths[t]
        pos += fields*4
    if len(layouts) != 2:
        raise ValueError("Missing browser DNA")
    for i, offset, size, count in blocks:
        if i in layouts:
            if size != layouts[i]*count:
                raise ValueError("Unexpected browser block size")
            for j in range(count):
                start = offset + j*layouts[i] + 96
                yield slice(start, start + 1090 + 256 + 256)


def clear_browser_fields(data):
    clean = bytearray(data)
    for span in browser_fields(data):
        clean[span] = bytes(span.stop - span.start)
    return bytes(clean)


def clean_new_build(path):
    """Run only on the new output of the builder, after Blender closes it."""
    path = Path(path)
    clean = clear_browser_fields(path.read_bytes())
    temp = path.with_suffix(".blend.tmp")
    with temp.open("xb") as f:
        f.write(clean)
    temp.replace(path)
