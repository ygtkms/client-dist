import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import verify_manifest as vm  # noqa: E402


def build(root: Path, files: dict, version="1.0.1", extra_entries=(), bom=False):
    (root / "files").mkdir(parents=True, exist_ok=True)
    entries = []
    for name, data in files.items():
        p = root / "files" / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        entries.append({"filename": name, "size": len(data), "hash": hashlib.md5(data).hexdigest()})
    entries.extend(extra_entries)
    manifest = {"files": entries, "version": version,
                "hostname": "https://raw.githubusercontent.com/o/r/main/files/"}
    text = json.dumps(manifest)
    (root / "manifest.json").write_text(("\ufeff" if bom else "") + text, encoding="utf-8")
    (root / "version.txt").write_text(version, encoding="utf-8")
    return manifest


class VerifyManifestTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_clean_release_passes(self):
        build(self.root, {"cs.exe": b"exe", "cstrike/a.dll": b"dll"}, bom=True)
        self.assertEqual(vm.check(self.root), [])

    def test_changed_file_is_caught(self):
        build(self.root, {"cs.exe": b"exe"})
        (self.root / "files" / "cs.exe").write_bytes(b"EXE")
        self.assertTrue(any("MD5" in p for p in vm.check(self.root)))

    def test_size_mismatch_is_caught(self):
        build(self.root, {"cs.exe": b"exe"})
        (self.root / "files" / "cs.exe").write_bytes(b"longer")
        self.assertTrue(any("size is" in p for p in vm.check(self.root)))

    def test_missing_and_unlisted_files(self):
        build(self.root, {"cs.exe": b"exe"})
        (self.root / "files" / "cs.exe").unlink()
        (self.root / "files" / "stray.dll").write_bytes(b"x")
        problems = vm.check(self.root)
        self.assertTrue(any("missing" in p for p in problems))
        self.assertTrue(any("stray.dll" in p for p in problems))

    def test_path_traversal_is_rejected(self):
        bad = {"filename": "../../evil.dll", "size": 1, "hash": "0" * 32}
        build(self.root, {"cs.exe": b"exe"}, extra_entries=[bad])
        self.assertTrue(any("unsafe" in p for p in vm.check(self.root)))

    def test_backslash_and_absolute_paths_are_rejected(self):
        for name in ("cstrike\\a.dll", "/etc/passwd", "C:/Windows/x.dll"):
            self.assertIsNotNone(vm.unsafe_name(name), name)

    def test_case_collision_is_caught(self):
        dup = {"filename": "CS.EXE", "size": 3, "hash": hashlib.md5(b"exe").hexdigest()}
        build(self.root, {"cs.exe": b"exe"}, extra_entries=[dup])
        self.assertTrue(any("case-insensitive" in p for p in vm.check(self.root)))

    def test_version_mismatch_is_caught(self):
        build(self.root, {"cs.exe": b"exe"}, version="1.0.2")
        (self.root / "version.txt").write_text("1.0.1", encoding="utf-8")
        self.assertTrue(any("version.txt" in p for p in vm.check(self.root)))

    def test_main_exit_codes(self):
        build(self.root, {"cs.exe": b"exe"})
        self.assertEqual(vm.main(["x", str(self.root)]), 0)
        (self.root / "files" / "cs.exe").write_bytes(b"zzz")
        self.assertEqual(vm.main(["x", str(self.root)]), 1)


if __name__ == "__main__":
    unittest.main()
