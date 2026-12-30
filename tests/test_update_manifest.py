import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import update_manifest as um  # noqa: E402
import verify_manifest as vm  # noqa: E402

HOST = "https://raw.githubusercontent.com/o/r/main/files/"


def entry(name: str, data: bytes) -> dict:
    return {"size": len(data), "filename": name, "hash": hashlib.md5(data).hexdigest()}


class UpdateManifestTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.files = {"hl.exe": b"exe", "valve/we've!.wav": b"wav", "cstrike/b.dll": b"b", "cstrike/a.dll": b"a"}
        for name, data in self.files.items():
            p = self.root / "files" / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
        # Not alphabetical on purpose: the existing order must be kept.
        manifest = {"files": [entry(n, d) for n, d in self.files.items()], "version": "1.0.1", "hostname": HOST}
        (self.root / "manifest.json").write_bytes(um.render(manifest).encode())
        (self.root / "version.txt").write_bytes(b"1.0.1")

    def tearDown(self):
        self.tmp.cleanup()

    def manifest(self):
        return json.loads((self.root / "manifest.json").read_text(encoding="utf-8-sig"))

    def test_render_matches_powershell_layout(self):
        text = (self.root / "manifest.json").read_bytes()
        self.assertTrue(text.startswith(b'{\r\n    "files":  [\r\n                  {\r\n'))
        self.assertIn(b'"filename":  "valve/we\\u0027ve!.wav"', text)
        self.assertTrue(text.endswith(b'\r\n    "hostname":  "' + HOST.encode() + b'"\r\n}'))
        self.assertNotIn(b"\n\n", text.replace(b"\r\n", b"\n"))

    def test_same_version_with_no_changes_is_byte_identical(self):
        before = (self.root / "manifest.json").read_bytes()
        changes = um.update(self.root, None)
        self.assertEqual(changes, {"changed": [], "removed": [], "added": []})
        self.assertEqual((self.root / "manifest.json").read_bytes(), before)

    def test_changed_added_and_removed_files(self):
        (self.root / "files/cstrike/b.dll").write_bytes(b"new b")
        (self.root / "files/hl.exe").unlink()
        (self.root / "files/cstrike/Z.cfg").write_bytes(b"z")
        (self.root / "files/cstrike/c.cfg").write_bytes(b"c")
        changes = um.update(self.root, "1.0.2")
        self.assertEqual(changes, {"changed": ["cstrike/b.dll"], "removed": ["hl.exe"],
                                   "added": ["cstrike/c.cfg", "cstrike/Z.cfg"]})
        names = [e["filename"] for e in self.manifest()["files"]]
        self.assertEqual(names, ["valve/we've!.wav", "cstrike/b.dll", "cstrike/a.dll", "cstrike/c.cfg", "cstrike/Z.cfg"])
        self.assertEqual(self.manifest()["version"], "1.0.2")
        self.assertEqual((self.root / "version.txt").read_bytes(), b"1.0.2")
        self.assertEqual(vm.check(self.root), [])

    def test_cli_rejects_bad_version(self):
        with self.assertRaises(SystemExit):
            um.main(["1.0.x", "--root", str(self.root)])


if __name__ == "__main__":
    unittest.main()
