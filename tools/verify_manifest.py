#!/usr/bin/env python3
"""Check that manifest.json matches the files the launcher will download.

The launcher reads manifest.json, compares each entry's size and MD5 with the
copy on the player's disk and downloads whatever differs from
<hostname><filename>. A wrong entry in the manifest means players either
re-download a file on every start or end up with a broken install, so this
script checks the manifest against the files before a release goes out.

Usage: python tools/verify_manifest.py [repo_root]
Exit code 0 means every check passed, 1 means at least one problem was found.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from pathlib import Path, PurePosixPath

FILES_DIR = "files"
MD5_RE = re.compile(r"^[0-9a-fA-F]{32}$")
VERSION_RE = re.compile(r"^\d+(\.\d+)*$")
CHUNK = 1 << 20


def md5_of(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def unsafe_name(name: str) -> str | None:
    """Return a reason if a manifest filename could escape the game folder."""
    if not name or name != name.strip():
        return "empty name or surrounding whitespace"
    if "\\" in name:
        return "backslash in path (use forward slashes)"
    if name.startswith("/") or re.match(r"^[A-Za-z]:", name):
        return "absolute path"
    if ".." in PurePosixPath(name).parts:
        return "contains '..'"
    if any(ord(ch) < 32 for ch in name):
        return "control character in path"
    return None


def check(root: Path) -> list[str]:
    problems: list[str] = []
    manifest_path = root / "manifest.json"
    try:
        # utf-8-sig: PowerShell's Out-File writes a BOM, json.load would choke on it.
        manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        return [f"cannot read manifest.json: {exc}"]

    entries = manifest.get("files")
    if not isinstance(entries, list) or not entries:
        return ["manifest.json has no 'files' list"]

    version = str(manifest.get("version", ""))
    if not VERSION_RE.match(version):
        problems.append(f"manifest version {version!r} is not a dotted number")
    version_txt = root / "version.txt"
    if version_txt.exists():
        on_disk = version_txt.read_text(encoding="utf-8-sig").strip()
        if on_disk != version:
            problems.append(f"version.txt says {on_disk!r} but manifest says {version!r}")

    hostname = str(manifest.get("hostname", ""))
    if not hostname.startswith("https://"):
        problems.append(f"hostname {hostname!r} is not an https URL")
    elif not hostname.endswith("/"):
        problems.append(f"hostname {hostname!r} must end with '/' so filenames append cleanly")

    files_root = root / FILES_DIR
    seen: dict[str, str] = {}
    listed: set[str] = set()
    for i, entry in enumerate(entries):
        where = f"files[{i}]"
        if not isinstance(entry, dict):
            problems.append(f"{where}: not an object")
            continue
        name = entry.get("filename")
        size = entry.get("size")
        digest = entry.get("hash")
        if not isinstance(name, str):
            problems.append(f"{where}: missing filename")
            continue
        where = f"{where} {name}"
        reason = unsafe_name(name)
        if reason:
            problems.append(f"{where}: unsafe filename, {reason}")
            continue
        # Players are on Windows, where Foo.dll and foo.dll are the same file.
        key = name.lower()
        if key in seen:
            problems.append(f"{where}: same path as {seen[key]!r} on a case-insensitive disk")
            continue
        seen[key] = name
        listed.add(name)
        if not isinstance(size, int) or size < 0:
            problems.append(f"{where}: size must be a non-negative integer")
        if not isinstance(digest, str) or not MD5_RE.match(digest):
            problems.append(f"{where}: hash must be 32 hex characters (MD5)")
        path = files_root / name
        if not path.is_file():
            problems.append(f"{where}: listed in manifest but missing from {FILES_DIR}/")
            continue
        if isinstance(size, int) and path.stat().st_size != size:
            problems.append(f"{where}: size is {path.stat().st_size}, manifest says {size}")
        if isinstance(digest, str) and MD5_RE.match(digest) and md5_of(path) != digest.lower():
            problems.append(f"{where}: MD5 does not match the file")

    if files_root.is_dir():
        for dirpath, _dirs, names in os.walk(files_root):
            for fname in names:
                rel = Path(dirpath, fname).relative_to(files_root).as_posix()
                if rel not in listed:
                    problems.append(f"{FILES_DIR}/{rel}: file is not in the manifest, launcher will never fetch it")
    return problems


def main(argv: list[str]) -> int:
    root = Path(argv[1]) if len(argv) > 1 else Path(__file__).resolve().parent.parent
    problems = check(root)
    if problems:
        for line in problems:
            print(f"error: {line}")
        print(f"{len(problems)} problem(s) found")
        return 1
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8-sig"))
    print(f"ok: version {manifest['version']}, {len(manifest['files'])} files match the manifest")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
