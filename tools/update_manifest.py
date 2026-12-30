#!/usr/bin/env python3
"""Update manifest.json and version.txt after files under files/ changed.

The manifest was first written by PowerShell's ConvertTo-Json, with its own
indentation, CRLF line ends and \\u0027 for apostrophes. This script writes the
same layout and keeps the existing order of entries, so a release diff shows
only the files that really changed:

- entries whose file changed get the new size and MD5
- entries whose file is gone are dropped
- files that are new are added at the end, sorted by path

Usage:
    python tools/update_manifest.py 1.0.251        # new version
    python tools/update_manifest.py --same-version # fix entries, keep the version
Run tools/verify_manifest.py afterwards.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_manifest import FILES_DIR, VERSION_RE, md5_of  # noqa: E402

ENTRY_INDENT = " " * 18
FIELD_INDENT = " " * 22


def quote(value: str) -> str:
    """JSON string the way ConvertTo-Json writes it."""
    text = json.dumps(value, ensure_ascii=False)
    for ch, esc in (("'", "\\u0027"), ("<", "\\u003c"), (">", "\\u003e"), ("&", "\\u0026")):
        text = text.replace(ch, esc)
    return text


def render(manifest: dict) -> str:
    entries = [
        f"{ENTRY_INDENT}{{\r\n"
        f"{FIELD_INDENT}\"size\":  {e['size']},\r\n"
        f"{FIELD_INDENT}\"filename\":  {quote(e['filename'])},\r\n"
        f"{FIELD_INDENT}\"hash\":  {quote(e['hash'])}\r\n"
        f"{ENTRY_INDENT}}}"
        for e in manifest["files"]
    ]
    return ("{\r\n    \"files\":  [\r\n" + ",\r\n".join(entries) + "\r\n              ],\r\n"
            f"    \"version\":  {quote(manifest['version'])},\r\n"
            f"    \"hostname\":  {quote(manifest['hostname'])}\r\n}}")


def scan(files_dir: Path) -> dict[str, Path]:
    return {p.relative_to(files_dir).as_posix(): p for p in files_dir.rglob("*") if p.is_file()}


def update(root: Path, version: str | None) -> dict[str, list[str]]:
    manifest_path = root / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    on_disk = scan(root / FILES_DIR)
    changes: dict[str, list[str]] = {"changed": [], "removed": [], "added": []}
    kept = []
    for entry in manifest["files"]:
        path = on_disk.pop(entry["filename"], None)
        if path is None:
            changes["removed"].append(entry["filename"])
            continue
        size = path.stat().st_size
        digest = md5_of(path)
        if size != entry["size"] or digest.lower() != str(entry["hash"]).lower():
            changes["changed"].append(entry["filename"])
            entry = {"size": size, "filename": entry["filename"], "hash": digest}
        kept.append(entry)
    for name in sorted(on_disk, key=str.lower):
        path = on_disk[name]
        kept.append({"size": path.stat().st_size, "filename": name, "hash": md5_of(path)})
        changes["added"].append(name)
    manifest["files"] = kept
    if version is not None:
        manifest["version"] = version
    manifest_path.write_bytes(render(manifest).encode("utf-8"))
    (root / "version.txt").write_bytes(manifest["version"].encode("utf-8"))
    return changes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("version", nargs="?", help="new release version, e.g. 1.0.251")
    group.add_argument("--same-version", action="store_true", help="keep the current version")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    args = parser.parse_args(argv)
    if args.version is not None and not VERSION_RE.match(args.version):
        parser.error(f"version must look like 1.0.251, got {args.version!r}")
    changes = update(args.root, None if args.same_version else args.version)
    for kind in ("changed", "added", "removed"):
        for name in changes[kind]:
            print(f"{kind:8} {name}")
    total = sum(len(v) for v in changes.values())
    print(f"{total} file(s) differ from the old manifest")
    return 0


if __name__ == "__main__":
    sys.exit(main())
