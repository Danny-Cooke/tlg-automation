"""QR codes for the TLG app's install page (plan job 22).

    pip install segno
    python scripts/make_team_qr.py https://team.tlg-beauty.co.uk/install

Writes team-app/web/install-qr.svg (shown on the install page on a computer)
and install-qr.png (large, for WhatsApp or printing for the salon wall). The
Team app workflow runs it before publishing, with the site's current address,
so the code always points where the app really is.
"""
from __future__ import annotations

import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "team-app" / "web"


def main() -> int:
    if len(sys.argv) != 2 or not sys.argv[1].startswith("https://"):
        print("usage: make_team_qr.py https://<site>/install")
        return 2
    import segno

    qr = segno.make(sys.argv[1], error="m", micro=False)
    qr.save(OUT / "install-qr.svg", scale=8, border=2, dark="#214541")
    qr.save(OUT / "install-qr.png", scale=20, border=4, dark="#214541")
    print(f"QR codes for {sys.argv[1]} written to {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
