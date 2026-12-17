# Counter-Strike 1.6 client update channel

[![Verify manifest](https://github.com/ygtkms/client-dist/actions/workflows/verify-manifest.yml/badge.svg)](https://github.com/ygtkms/client-dist/actions/workflows/verify-manifest.yml)

A Counter-Strike 1.6 client launcher downloads its updates from this repo. On every start it reads `manifest.json`, compares each listed file with the copy on the player's disk and fetches any file whose size or MD5 differs from `hostname` + `filename`.

## Layout

| Path | What it is |
|---|---|
| `manifest.json` | Release version, base download URL and one entry per file |
| `version.txt` | The same version string |
| `files/` | The files players download, laid out the way they sit in the game folder |
| `tools/verify_manifest.py` | Release check, see below |

Each entry in `files` has a `filename` relative to `files/` with forward slashes, a `size` in bytes and an MD5 `hash`:

```json
{ "filename": "cstrike/autobuy.txt", "size": 2048, "hash": "<md5 hex>" }
```

## Checking a release

With almost 5,000 files, one stale hash is easy to miss, and it makes every player download that file again on each start. Run the check before pushing a new version:

```sh
python tools/verify_manifest.py
```

It fails if:

- a listed file is missing, or its size or MD5 doesn't match
- a file sits in `files/` but isn't in the manifest
- a filename could write outside the game folder (`..`, absolute paths, backslashes)
- two entries differ only by letter case, which is the same file on Windows
- `version.txt` and the manifest disagree, or `hostname` isn't an https URL ending in `/`

GitHub Actions runs the same check and its unit tests on every push and pull request, using only the Python standard library.
