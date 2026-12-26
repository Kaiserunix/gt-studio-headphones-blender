"""Read-only checks for the delivery tree. Diagnostics never echo matched values."""
import os
from pathlib import Path
import re
import struct
from urllib.parse import unquote_to_bytes

from blend_ui import browser_fields
from png_privacy import chunks, TEXT

PLATES = ("01_hero_three_quarter", "02_driver_cutaway_or_detail",
          "03_fold_hinge_detail", "04_controls_cable_rear")
REQUIRED = {"gt_studio_headphones.blend", "README.md", "GT_SPEC_AND_TASKS.md",
            "LICENSE_AND_PROVENANCE.md", "UNIQUENESS_MANIFEST.md",
            "scripts/build_gt_headphones.py", "scripts/verify_gt_headphones.py",
            "scripts/render_6views.py", "scripts/render_final_media.py",
            "scripts/blend_ui.py", "scripts/privacy_audit.py", "scripts/png_privacy.py",
            "previews/headphones_demo.mp4", "previews/six_view_audit.png"}
REQUIRED.update("previews/" + name + ".png" for name in PLATES)

# Boundaries distinguish path prefixes from floats in mesh buffers and URLs.
PATHS = re.compile(
    rb"(?<![a-z0-9_])[a-z]:[/\\](?=[\w./\\ -]{5}|[\w.-]+[/\\])"
    rb"|(?<![a-z0-9_/])/(?:home|users|volumes|private|tmp|mnt|media|root|opt|var|usr|etc|srv|data|run)/"
    rb"|(?<![a-z0-9_])\\\\[a-z0-9_.-]+\\[a-z0-9_$.-]+"
    rb"|file:/{2,}|\\(?:users|documents and settings)\\", re.I)
WIDE = re.compile(rb"(?:[\x20-\x7e]\x00){4,}")


def account_names(root):
    # Home variables may point at a temporary runtime. Include the workspace owner.
    values = {os.getenv(key, "") for key in ("USERNAME", "USER", "LOGNAME")}
    for parent in root.parents:
        if parent.parent.name.casefold() in ("users", "home"):
            values.add(parent.name)
    return {v.casefold().encode("utf8") for v in values if v}


def scan_bytes(blob, names, *, text=False):
    values = [blob.lower()]
    if re.search(rb"%(?:2[fF]|3[aA]|5[cC])", blob):
        values.append(unquote_to_bytes(blob).lower())
    # For both byte orders, the ASCII portion alternates with NUL.
    if b"\0" in blob:
        values.append(b"\n".join(m[0][::2] for m in WIDE.finditer(blob)).lower())
    found = set()
    for data in values:
        if PATHS.search(data) or (text and re.search(rb"(?<![a-z0-9_])[a-z]:[/\\]", data)):
            found.add("absolute path")
        for name in names:
            if name in data and (len(name) >= 4 or
                                 re.search(rb"(?<!\w)" + re.escape(name) + rb"(?!\w)", data)):
                found.add("account")
    for name in names:
        if any(name.decode().encode(enc) in blob.lower() for enc in ("utf-16-le", "utf-16-be")):
            found.add("wide account")
    return found


def mp4_boxes(data, parent=None):
    offset = 0
    boxes = []
    while offset < len(data):
        size, kind = struct.unpack_from(">I4s", data, offset)
        header = 8
        if size == 1:
            size, = struct.unpack_from(">Q", data, offset+8)
            header = 16
        if size == 0:
            size = len(data)-offset
        if size < header or size > len(data)-offset:
            raise ValueError("Invalid MP4 box")
        boxes.append(kind)
        if parent == b"udta" and kind != b"meta":
            raise ValueError("Unexpected MP4 user data")
        if parent == b"meta" and kind not in (b"hdlr", b"ilst"):
            raise ValueError("Unexpected MP4 metadata field")
        if kind == b"ilst" and size != header:
            raise ValueError("Nonempty MP4 metadata list")
        if kind == b"uuid":
            raise ValueError("Private MP4 box")
        if kind in (b"moov", b"trak", b"mdia", b"udta", b"meta"):
            # FFmpeg may write an empty iTunes tag list even in bitexact mode.
            skip = 4 if kind == b"meta" else 0
            boxes.extend(mp4_boxes(data[offset+header+skip:offset+size], kind))
        offset += size
    return boxes


def audit(root, blend, screens):
    root = Path(root).resolve()
    if Path(blend).resolve() != root / "gt_studio_headphones.blend":
        raise ValueError("Open the delivery scene")
    files = set()
    for pattern in ("*.blend", "*.md", "scripts/**/*.py", "previews/**/*.png", "previews/**/*.mp4"):
        files.update(p.relative_to(root).as_posix() for p in root.glob(pattern) if p.is_file())
    files.difference_update({"HANDOFF.md", "AGENTS.md"})
    if REQUIRED - files:
        raise ValueError(f"Incomplete delivery, missing {len(REQUIRED-files)} files")
    names = account_names(root)
    if not names:
        raise ValueError("Local account unavailable for privacy audit")
    failures = []
    png_count = text_count = browsers = fields = 0
    for rel in sorted(files):
        path = root / rel
        if not path.resolve().is_relative_to(root):
            raise ValueError("External link in delivery")
        data = path.read_bytes()
        suffix = path.suffix.lower()
        flags = scan_bytes(data, names, text=suffix in {".md", ".py"}) | scan_bytes(rel.encode(), names)
        if not data:
            flags.add("empty")
        if suffix == ".png":
            png_count += 1
            kinds = []
            for kind, block in chunks(data):
                kinds.append(kind)
                if kind != b"IDAT":
                    flags.update(scan_bytes(block[8:-4], names, text=True))
                # Blender emits a TIFF directory with only 72 dpi X/Y resolution.
                if kind == b"eXIf" and block[8:-4] != bytes.fromhex(
                        "4d4d002a00000018000000480000000100000048000000010002"
                        "011a00050000000100000008011b0005000000010000001000000000"):
                    flags.add("unrecognized EXIF")
            text_count += sum(kind in TEXT for kind in kinds)
            if TEXT.intersection(kinds):
                flags.add("PNG metadata")
            if b"IDAT" not in kinds:
                flags.add("missing image")
        elif suffix == ".blend":
            for span in browser_fields(data):
                fields += 1
                if any(data[span]):
                    flags.add("saved browser path")
        elif suffix == ".mp4":
            atoms = mp4_boxes(data)
            if atoms.index(b"moov") > atoms.index(b"mdat"):
                flags.add("missing faststart")
            print("MP4 moov_before_mdat", atoms.index(b"moov") < atoms.index(b"mdat"),
                  "nonempty_tag_lists=0")
        elif suffix in {".md", ".py"}:
            data.decode("utf-8-sig")
        if flags:
            failures.append((rel, sorted(flags)))
        print("PRIVACY", rel, "bytes", len(data), "issues", len(flags))
    for screen in screens:
        for area in screen.areas:
            for space in area.spaces:
                if space.type != "FILE_BROWSER":
                    continue
                browsers += 1
                params = space.params
                if params and (params.directory or params.filename):
                    failures.append(("UI", "browser directory or filename"))
    print(f"privacy_files={len(files)} png={png_count} png_text_chunks={text_count} "
          f"browser_blocks={fields} browser_spaces={browsers} leaks={len(failures)}")
    if failures:
        raise AssertionError(failures)
