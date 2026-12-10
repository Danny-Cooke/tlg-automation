"""Draw the TLG team app's home-screen icons (plan job 22): a teal square with
a gold looking-glass ring. Pure Python (zlib), no image library.

    python3 scripts/make_team_icons.py    -> team-app/web/icons/*.png

Placeholder art until the salon supplies its logo; rerun after changing.
"""
from __future__ import annotations

import struct
import zlib
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "team-app" / "web" / "icons"
TEAL = (47, 95, 90)
GOLD = (200, 162, 74)
PAPER = (251, 250, 247)


def png(size: int, ring: float, path: Path) -> None:
    """ring: outer radius of the ring as a fraction of half the size."""
    c = (size - 1) / 2
    outer = ring * size / 2
    width = max(2.0, size * 0.045)
    handle = (outer - width, outer * 1.75)  # the glass's handle, down and to the right
    rows = []
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            dx, dy = x - c, y - c
            d = (dx * dx + dy * dy) ** 0.5
            colour = TEAL
            if outer - width <= d <= outer:
                colour = GOLD
            elif d < outer - width:
                colour = (58, 112, 106)
            # handle: a thick diagonal stroke from the ring outwards
            t = (dx + dy) / 2 ** 0.5
            n = abs(dx - dy) / 2 ** 0.5
            if handle[0] <= t <= handle[1] and n <= width * 0.8 and d > outer - width:
                colour = GOLD
            row += bytes(colour)
        rows.append(bytes(row))
    raw = zlib.compress(b"".join(rows), 9)

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
    data += chunk(b"IDAT", raw) + chunk(b"IEND", b"")
    path.write_bytes(data)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    png(192, 0.48, OUT / "icon-192.png")
    png(512, 0.48, OUT / "icon-512.png")
    png(512, 0.36, OUT / "maskable-512.png")  # inside the maskable safe zone
    png(180, 0.48, OUT / "apple-touch-icon.png")
    print("Icons written to", OUT)


if __name__ == "__main__":
    main()
