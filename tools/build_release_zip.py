#!/usr/bin/env python3
"""Build a deterministic UTC slim plugin ZIP and SHA256SUMS.txt using Python stdlib only."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins" / "webapp7"
DEFAULT_EPOCH = 1797984000  # 2026-12-23T00:00:00Z


# Authoritative even when this script runs outside CI or without the tests.
PLUGIN_FILES = frozenset({
    ".claude-plugin/plugin.json",
    ".codex-plugin/plugin.json",
    "LICENSE",
    "README.md",
    "assets/icon.png",
    "plugin.json",
    "skills/webapp7/SKILL.md",
    "skills/webapp7/agents/openai.yaml",
    "skills/webapp7/references/cache-gate.md",
    "skills/webapp7/references/frameworks.md",
    "skills/webapp7/references/motion.md",
    "skills/webapp7/references/pwa.md",
    "skills/webapp7/references/starter.md",
    "skills/webapp7/references/webapp-principles.md",
})
PLUGIN_DIRS = {
    parent.as_posix()
    for name in PLUGIN_FILES
    for parent in PurePosixPath(name).parents
    if parent.parts
}


def _check_path(path: Path, *, directory: bool) -> os.stat_result:
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError(f"linked path is not allowed: {path}")
    if directory:
        if not stat.S_ISDIR(info.st_mode):
            raise ValueError(f"expected directory: {path}")
    elif not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError(f"expected unlinked regular file: {path}")
    return info


def read_payload() -> dict[str, bytes]:
    # Inspect each directory before traversing it, including the two parents
    # above the allowlist. Never open a manifest until the full tree passes.
    _check_path(PLUGIN.parent, directory=True)
    pending = [PLUGIN]
    entries = {}
    while pending:
        directory = pending.pop()
        _check_path(directory, directory=True)
        for path in directory.iterdir():
            name = path.relative_to(PLUGIN).as_posix()
            if name in PLUGIN_DIRS:
                pending.append(path)
            elif name in PLUGIN_FILES:
                entries[name] = _check_path(path, directory=False)
            else:
                raise ValueError(f"unexpected plugin entry: {name}")
    missing = PLUGIN_FILES.difference(entries)
    if missing:
        raise ValueError(f"missing plugin files: {', '.join(sorted(missing))}")

    payload = {}
    for name in sorted(entries):
        with (PLUGIN / name).open("rb") as stream:
            current = os.fstat(stream.fileno())
            if not os.path.samestat(entries[name], current) or current.st_nlink != 1:
                raise ValueError(f"plugin file changed during validation: {name}")
            payload[name] = stream.read()
    return payload


def _zip_datetime() -> tuple[int, int, int, int, int, int]:
    epoch = int(os.environ.get("SOURCE_DATE_EPOCH", str(DEFAULT_EPOCH)))
    t = dt.datetime.fromtimestamp(epoch, tz=dt.timezone.utc)
    return (t.year, t.month, t.day, t.hour, t.minute, t.second)


def build_zip(out_dir: Path) -> tuple[Path, Path, str]:
    files = read_payload()
    manifest = json.loads(files["plugin.json"].decode("utf-8"))
    version = manifest.get("version") if isinstance(manifest, dict) else None
    if not isinstance(version, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.+_-]*", version):
        raise ValueError("invalid plugin version for release filename")
    if out_dir.resolve().is_relative_to(PLUGIN):
        raise ValueError("the release output directory must be outside the plugin")
    stamp = _zip_datetime()
    zip_name = f"webapp7-plugin-{version}.zip"
    zip_path = out_dir / zip_name
    sums_path = out_dir / "SHA256SUMS.txt"

    # Stage both artifacts only after successful validation. Publish by
    # replacement so an existing output file is never opened for writing.
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out_dir) as tmp:
        archive = Path(tmp) / zip_name
        checksum = Path(tmp) / sums_path.name
        # Stored, not compressed: what a compressor writes depends on its version. These bytes are the same everywhere.
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_STORED) as zf:
            for name, data in files.items():
                info = zipfile.ZipInfo(filename="webapp7/" + name, date_time=stamp)
                info.create_system = 3  # Unix
                info.external_attr = 0o100644 << 16
                zf.writestr(info, data)
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        checksum.write_bytes(f"{digest}  {zip_name}\n".encode("utf-8"))
        archive.replace(zip_path)
        checksum.replace(sums_path)
    return zip_path, sums_path, digest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="Output directory for ZIP and SHA256SUMS.txt")
    parser.add_argument("--check-temp", action="store_true", help="Build twice in temp dirs and verify determinism.")
    args = parser.parse_args(argv)

    if args.check_temp:
        with tempfile.TemporaryDirectory() as d1, tempfile.TemporaryDirectory() as d2:
            z1, _, h1 = build_zip(Path(d1))
            z2, _, h2 = build_zip(Path(d2))
            if h1 != h2 or z1.read_bytes() != z2.read_bytes():
                print("ERROR: release ZIP build is not deterministic.", file=sys.stderr)
                return 1
            print(f"OK: deterministic slim ZIP ({z1.stat().st_size:,} B, sha256={h1[:16]}...).")
        return 0

    out_dir = args.out or (ROOT / "dist")
    zip_path, sums_path, digest = build_zip(out_dir)
    print(f"Built {zip_path.name} ({zip_path.stat().st_size:,} bytes) sha256={digest}")
    print(f"Wrote {sums_path.name}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, OverflowError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        raise SystemExit(1)
