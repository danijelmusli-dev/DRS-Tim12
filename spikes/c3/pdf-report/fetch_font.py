"""Download DejaVu Sans (regular + bold) from the official DejaVu GitHub release into ./fonts/.

DejaVu fonts are free to redistribute (Bitstream Vera derived licence, https://dejavu-fonts.github.io/License.html).
The real Engine will get the TTF from the Docker image (Debian package ``fonts-dejavu-core``) or a vendored copy;
that choice belongs to C4 (Dockerfile owner).
"""

from __future__ import annotations

import hashlib
import io
import sys
import urllib.request
import zipfile
from pathlib import Path

RELEASE_URL = "https://github.com/dejavu-fonts/dejavu-fonts/releases/download/version_2_37/dejavu-fonts-ttf-2.37.zip"
WANTED = ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf")
FONTS_DIR = Path(__file__).resolve().parent / "fonts"
TIMEOUT_SECONDS = 60


def main() -> int:
    FONTS_DIR.mkdir(exist_ok=True)
    if all((FONTS_DIR / name).exists() for name in WANTED):
        print("fonts already present")
        return 0
    with urllib.request.urlopen(RELEASE_URL, timeout=TIMEOUT_SECONDS) as response:
        archive = response.read()
    print(f"downloaded {len(archive)} bytes, sha256={hashlib.sha256(archive).hexdigest()}")
    with zipfile.ZipFile(io.BytesIO(archive)) as zf:
        for member in zf.namelist():
            name = Path(member).name
            if name in WANTED:
                target = FONTS_DIR / name
                target.write_bytes(zf.read(member))
                print(f"wrote {target.name}, sha256={hashlib.sha256(target.read_bytes()).hexdigest()}")
    missing = [name for name in WANTED if not (FONTS_DIR / name).exists()]
    if missing:
        print(f"missing in archive: {missing}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
