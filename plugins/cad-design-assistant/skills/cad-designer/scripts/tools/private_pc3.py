"""Create a private PDF configuration from this machine's existing PC3 driver."""

import argparse
import re
import struct
import zlib
from pathlib import Path


def create(source, destination):
    source = Path(source)
    destination = Path(destination)
    if destination.exists():
        raise FileExistsError(destination)
    raw = source.read_bytes()
    if not raw.startswith(b"PIAFILEVERSION_2.0,PC3VER1,compress\r\npmzlibcodec"):
        raise ValueError("Unsupported PC3 format")
    checksum, unpacked_size, packed_size = struct.unpack("<III", raw[48:60])
    packed = raw[60:]
    content = zlib.decompress(packed)
    if checksum != zlib.adler32(packed) or unpacked_size != len(content) or packed_size != len(packed):
        raise ValueError("Source PC3 integrity check failed")
    updated, count = re.subn(rb'(name="View_New_File\s+value=)TRUE', rb'\1FALSE', content)
    if count == 0 and b'name="View_New_File\r\n  value=FALSE' not in content:
        raise ValueError("PC3 viewer setting was not found")
    packed = zlib.compress(updated)
    header = raw[:48] + struct.pack("<III", zlib.adler32(packed), len(updated), len(packed))
    destination.write_bytes(header + packed)
    if zlib.decompress(destination.read_bytes()[60:]) != updated:
        raise RuntimeError("Private PC3 verification failed")
    return destination


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(create(args.source, args.output))
