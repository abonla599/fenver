"""Create two deterministic, metadata-free PNGs for isolated test galleries.

No existing files are read or overwritten. No device operation or upload.
"""
import argparse
from pathlib import Path
import struct
import zlib


def chunk(name, data):
    payload = name + data
    return struct.pack(">I", len(data)) + payload + struct.pack(">I", zlib.crc32(payload))


def png(color, size=64):
    # Distinct solid RGB swatches. No EXIF, timestamp or personal metadata.
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress((b"\x00" + bytes(color) * size) * size)) + chunk(b"IEND", b""))


def create(destination):
    # A new directory is mandatory; never overwrite an existing fixture.
    destination.mkdir(mode=0o700, exist_ok=False)
    for name, color in (("synthetic-coral.png", (231, 105, 91)), ("synthetic-teal.png", (41, 169, 160))):
        with (destination / name).open("xb") as stream:
            stream.write(png(color))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="new local fixture directory")
    create(parser.parse_args().out)
