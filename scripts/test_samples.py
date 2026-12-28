"""Parallel local sample-archive runner for open-awl (pure stdlib)."""

from __future__ import annotations

import argparse
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SRC_DIR = _REPO_ROOT / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

_EXTENSIONS = (".zip", ".s7p")
_DEFAULT_DIRS = ("Samples",)


def _default_workers() -> int:
    return max(1, min(os.cpu_count() or 1, 8))


def _find_default_samples_dir() -> Path | None:
    for name in _DEFAULT_DIRS:
        candidate = _REPO_ROOT / name
        if candidate.is_dir():
            return candidate
    return None


def _run_one(sample_path: str) -> tuple[str, bool, str, float]:
    """Top-level spawn-safe worker for a single Classic STEP 7 sample."""
    t0 = time.perf_counter()
    try:
        from open_awl.project import load_project

        proj = load_project(Path(sample_path))
        dt = time.perf_counter() - t0
        summary = f"blocks={len(proj.blocks)} symbols={len(proj.symbols)}"
        return (sample_path, True, summary, dt)
    except Exception as exc:  # noqa: BLE001 - report per-sample failures without aborting pool
        dt = time.perf_counter() - t0
        return (sample_path, False, f"{type(exc).__name__}: {exc}", dt)


def _discover_samples(root: Path) -> list[Path]:
    return sorted(
        {
            p.parent if p.suffix.lower() == ".s7p" else p
            for p in root.rglob("*")
            if p.is_file() and p.suffix.lower() in _EXTENSIONS
        }
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Smoke-test local STEP 7 samples in parallel.")
    parser.add_argument(
        "samples_dir",
        nargs="?",
        help="Optional directory containing sample archives (defaults to Samples/).",
    )
    parser.add_argument(
        "-j",
        "--workers",
        type=int,
        default=_default_workers(),
        help="Worker processes (default: min(cpu_count, 8); use 1 for sequential debugging).",
    )
    args = parser.parse_args(argv)

    root = Path(args.samples_dir).resolve() if args.samples_dir else _find_default_samples_dir()
    if root is None or not root.is_dir():
        print("No local samples directory found; skipping.")
        return 0

    samples = _discover_samples(root)
    if not samples:
        print(f"No matching sample files ({', '.join(_EXTENSIONS)}) under {root}; skipping.")
        return 0

    workers = max(1, args.workers)
    sample_strs = [str(p) for p in samples]
    t0 = time.perf_counter()

    if workers == 1 or len(sample_strs) == 1:
        results = [_run_one(p) for p in sample_strs]
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(_run_one, sample_strs))

    results.sort(key=lambda item: item[0])
    failed = 0
    for path_str, ok, info, dt in results:
        rel = os.path.relpath(path_str, root)
        tag = "OK" if ok else "FAIL"
        if not ok:
            failed += 1
        print(f"[{tag}] {rel} ({dt:.2f}s) - {info}")

    total_dt = time.perf_counter() - t0
    print(f"Summary: {len(results) - failed}/{len(results)} passed, {failed} failed ({total_dt:.2f}s, workers={workers})")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
