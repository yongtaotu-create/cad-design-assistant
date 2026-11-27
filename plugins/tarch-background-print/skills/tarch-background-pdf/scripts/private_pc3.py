"""Make a private no-viewer PDF PC3 from the selected CAD's own configuration."""
from pathlib import Path
import re
import struct
import zlib

HEADER = b'PIAFILEVERSION_2.0,PC3VER1,compress\r\npmzlibcodec'


def decode(data):
    if data[:48] != HEADER or len(data) < 60:
        raise ValueError('Unsupported PC3 format; original was left untouched')
    checksum, raw_size, compressed_size = struct.unpack('<III', data[48:60])
    compressed = data[60:]
    if len(compressed) != compressed_size or zlib.adler32(compressed) != checksum:
        raise ValueError('PC3 checksum or compressed size mismatch')
    raw = zlib.decompress(compressed)
    if len(raw) != raw_size:
        raise ValueError('PC3 uncompressed size mismatch')
    return raw


def disable_viewer(data):
    raw = decode(data)
    raw, count = re.subn(rb'(name="View_New_File\s+value=)(?:TRUE|FALSE)', rb'\g<1>FALSE', raw)
    if count != 1:
        raise ValueError('PC3 has no unique View_New_File setting; cannot guarantee background operation')
    compressed = zlib.compress(raw, 9)
    return HEADER + struct.pack('<III', zlib.adler32(compressed), len(raw), len(compressed)) + compressed


def content(environment, bundled):
    bundled = Path(bundled)
    raw = decode(bundled.read_bytes())
    driver = re.search(rb'\bdriver_pathname="([^\r\n]+)', raw)
    # Keep the proven PC3 byte for byte only in the existing 2020/V7 installation.
    if environment['release'] == '23.1' and environment['tarch_version'] == 7 and driver:
        driver_path = driver[1].decode('mbcs')
        if str(Path(driver_path).parent.parent).casefold() == str(Path(environment['cad']).parent).casefold():
            return bundled.read_bytes()
    source = environment.get('pc3_source')
    if not source or not Path(source).is_file():
        raise ValueError('No native PDF PC3 detected for selected CAD; configure its DWG To PDF printer first')
    data = Path(source).read_bytes()
    raw = decode(data)
    if b'canonical_model_name="pdf' not in raw or b'file_only=TRUE' not in raw:
        raise ValueError('Selected native PC3 is not an Autodesk PDF file plotter')
    return disable_viewer(data)
