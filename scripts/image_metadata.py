"""Read PNG, JPEG and WebP dimensions without an additional runtime dependency.

This only reads container headers; it does not decode or validate image content.
Unknown or truncated headers return None so optional artwork can be skipped.
"""
from __future__ import annotations
import struct


def dimensions(data: bytes) -> tuple[int, int] | None:
    result = None
    if len(data) >= 24 and data[:8] == b'\x89PNG\r\n\x1a\n' and data[12:16] == b'IHDR':
        result = struct.unpack_from('>II', data, 16)
    elif data[:2] == b'\xff\xd8':
        at = 2
        while at + 4 <= len(data):
            if data[at] != 255:
                break
            while at < len(data) and data[at] == 255:
                at += 1
            if at >= len(data):
                break
            marker = data[at]; at += 1
            if marker in (0xD9, 0xDA):
                break
            if marker == 1 or 0xD0 <= marker <= 0xD8:
                continue
            if at + 2 > len(data):
                break
            size = int.from_bytes(data[at:at+2], 'big')
            if size < 2 or at + size > len(data):
                break
            if marker in (0xC0,0xC1,0xC2,0xC3,0xC5,0xC6,0xC7,0xC9,0xCA,0xCB,0xCD,0xCE,0xCF) and size >= 7:
                height,width = struct.unpack_from('>HH',data,at+3)
                result = (width,height)
                break
            at += size
    elif len(data) >= 20 and data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        at = 12
        while at + 8 <= len(data):
            kind = data[at:at+4]; size = int.from_bytes(data[at+4:at+8],'little'); at += 8
            if at + size > len(data):
                break
            chunk = data[at:at+size]
            if kind == b'VP8X' and size >= 10:
                result = (1+int.from_bytes(chunk[4:7],'little'),1+int.from_bytes(chunk[7:10],'little'))
                break
            if kind == b'VP8 ' and size >= 10 and chunk[3:6] == b'\x9d\x01\x2a':
                result = (int.from_bytes(chunk[6:8],'little') & 0x3fff,int.from_bytes(chunk[8:10],'little') & 0x3fff)
                break
            if kind == b'VP8L' and size >= 5 and chunk[0] == 0x2f:
                bits = int.from_bytes(chunk[1:5],'little')
                result = (1+(bits & 0x3fff),1+((bits >> 14) & 0x3fff))
                break
            at += size + size % 2
    return result if result and all(n > 0 for n in result) else None
