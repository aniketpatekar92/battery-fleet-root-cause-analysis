"""Phase 0: download + unzip the 7 NASA Randomized Battery Usage parts, with retries.

Source (verified 2026-12-03 via the data.nasa.gov catalog API):
  https://data.nasa.gov/dataset/randomized-battery-usage-1-random-walk  (parts 1-7 on the same portal)
Citation: B. Bole, C. Kulkarni, M. Daigle, "Randomized Battery Usage Data Set", NASA Prognostics
Data Repository, NASA Ames Research Center. Paper: PHM Society Annual Conference 2014.
The data.nasa.gov links redirect to short-lived signed S3 URLs; first attempts sometimes time out.
"""
from __future__ import annotations

import time
import urllib.request
import zipfile
from pathlib import Path

from . import config as C


def download(data_dir: Path, parts=None, retries: int = 6, timeout: int = 900) -> list[Path]:
    raw = Path(data_dir) / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    out = []
    for p in parts or C.PARTS:
        name = C.PARTS[p]["zip"]
        dest = raw / name
        if dest.exists() and dest.stat().st_size > 1_000_000 and zipfile.is_zipfile(dest):
            print(f"  part {p}: already downloaded ({dest.stat().st_size:,} bytes)")
            out.append(dest)
            continue
        url = f"{C.NASA_BASE_URL}/{name}"
        for attempt in range(1, retries + 1):
            try:
                print(f"  part {p}: downloading (attempt {attempt}) {url}", flush=True)
                tmp = dest.with_suffix(".part")
                with urllib.request.urlopen(url, timeout=timeout) as r, open(tmp, "wb") as f:
                    while chunk := r.read(1 << 20):
                        f.write(chunk)
                if not zipfile.is_zipfile(tmp):
                    raise IOError("downloaded file is not a zip")
                tmp.rename(dest)
                print(f"  part {p}: ok ({dest.stat().st_size:,} bytes)")
                break
            except Exception as e:  # network errors are expected; retry with backoff
                print(f"  part {p}: failed ({e}); retrying", flush=True)
                time.sleep(min(60, 5 * attempt))
        else:
            raise RuntimeError(f"part {p} failed after {retries} attempts")
        out.append(dest)
    return out


def unzip(data_dir: Path) -> int:
    raw, dst = Path(data_dir) / "raw", Path(data_dir) / "unzipped"
    dst.mkdir(parents=True, exist_ok=True)
    for z in sorted(raw.glob("*.zip")):
        folder = dst / z.stem.split(".", 1)[1]
        if not folder.exists():
            with zipfile.ZipFile(z) as zf:
                zf.extractall(dst)
    n = len(list(dst.glob("*/data/Matlab/*.mat")))
    print(f"  {n} .mat files under {dst}")
    return n
