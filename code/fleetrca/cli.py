"""Phase 6: one command from raw files to playbooks.

  python -m fleetrca.cli run-all                     # everything, default paths
  python -m fleetrca.cli download --data-dir ../rca-data
  python -m fleetrca.cli ingest --cells RW21,RW22    # quick partial run
  python -m fleetrca.cli detect | diagnose | impact | report
Each stage reads/writes files in --out, so any stage can be re-run alone.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from . import config as C


def _cells(a):
    cells = [c.strip() for c in a.cells.split(",")] if a.cells else None
    if a.parts:
        ps = [int(p) for p in a.parts.split(",")]
        cells = (cells or []) + [c for p in ps for c in C.PARTS[p]["cells"]]
    return cells


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="fleetrca", description="Battery fleet root-cause pipeline (NASA RW lab data)")
    ap.add_argument("command", choices=["download", "ingest", "features", "detect", "diagnose", "impact", "report", "run-all"])
    ap.add_argument("--data-dir", default=str(C.DEFAULT_DATA_DIR), help="folder with raw/ and unzipped/ (outside the repo)")
    ap.add_argument("--out", default=str(C.DEFAULT_OUT_DIR), help="results folder")
    ap.add_argument("--cells", default="", help="comma list, e.g. RW21,RW22 (ingest only)")
    ap.add_argument("--parts", default="", help="comma list of parts 1-7 (ingest only)")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--threshold", type=float, default=C.ROBUST_Z_THRESHOLD)
    ap.add_argument("--assumptions", default=str(C.PROJECT_ROOT / "assumptions.py"))
    ap.add_argument("--skip-download", action="store_true")
    a = ap.parse_args(argv)
    out, data = Path(a.out), Path(a.data_dir)
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    steps = [a.command] if a.command != "run-all" else (["ingest"] if a.skip_download else ["download", "ingest"]) + \
        ["features", "detect", "diagnose", "impact", "report"]
    for s in steps:
        print(f"[{time.time()-t0:6.1f}s] {s}", flush=True)
        if s == "download":
            from . import download
            download.download(data); download.unzip(data)
        elif s == "ingest":
            from . import ingest
            dq = ingest.run(data, out, _cells(a), a.workers)
            print(f"  {len(dq)} cells, {int(dq['n_samples'].sum()):,} samples")
        elif s == "features":
            from . import features
            _, _, cs = features.run(out)
            print(f"  features for {len(cs)} cells")
        elif s == "detect":
            from . import detect
            r = detect.run(out, a.threshold)
            sc = r["scores"]
            print(f"  alerts: {int((sc.level=='alert').sum())}, watch: {int((sc.level=='watch').sum())}, "
                  f"data-quality findings: {len(r['dq_findings'])}")
        elif s == "diagnose":
            from . import rootcause
            fs = rootcause.run(out)
            print(f"  {len(fs)} findings")
        elif s == "impact":
            from . import impact
            r = impact.run(out, Path(a.assumptions))
            b = r["scenarios"].set_index("scenario").loc["base"]
            print(f"  ILLUSTRATIVE base case: ${b['total_usd_yr1']:,.0f} in year 1 (see impact_scenarios.csv)")
        elif s == "report":
            from . import report
            r = report.run(out)
            print(f"  report: {r['report']}  playbooks: {len(r['playbooks'])}")
    print(f"[{time.time()-t0:6.1f}s] done. Outputs in {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
