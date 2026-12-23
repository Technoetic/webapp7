"""The executable companion must stay outside all three host payloads."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from tools import build_cache_release as release

ROOT = Path(__file__).resolve().parents[1]


class Distribution(unittest.TestCase):
    def test_release_bytes_match_sources_and_the_existing_slim_builder(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            os.environ.pop("SOURCE_DATE_EPOCH", None)
            plugin, _, _ = release.slim.build_zip(root / "slim")
            target = root / "all"
            results = release.build(target)
            self.assertEqual(len(results), 2)
            self.assertEqual(plugin.read_bytes(), (target / plugin.name).read_bytes())
            expected = {name: hashlib.sha256((target / name).read_bytes()).hexdigest() for name in results}
            self.assertEqual(results, expected)
            self.assertEqual((target / "SHA256SUMS.txt").read_bytes(),
                             "".join(f"{h}  {n}\n" for n, h in expected.items()).encode())
            kit = target / plugin.name.replace("-plugin-", "-cachekit-")
            with zipfile.ZipFile(kit) as archive:
                payload = release.read_kit()
                self.assertEqual(archive.namelist(), ["cachekit/" + name for name in payload])
                self.assertIn("LICENSE", payload)
                for info in archive.infolist():
                    self.assertEqual((info.date_time, info.compress_type, info.create_system, info.external_attr >> 16),
                                     ((2026, 12, 23, 0, 0, 0), zipfile.ZIP_STORED, 3, 0o100644), info.filename)
                for name, body in payload.items():
                    self.assertEqual(archive.read("cachekit/" + name), body)
                archive.extractall(root / "unpacked")
            result = subprocess.run([sys.executable, "-I", "-B", "cachekit/gate.py", "demo",
                                     "--worker", "--http-only"], cwd=root / "unpacked", capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["status"], "http-only")

    def test_unexpected_or_missing_files_cannot_be_released(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            kit = root / "cachekit"
            shutil.copytree(release.KIT, kit, ignore=shutil.ignore_patterns("__pycache__"))
            out = root / "out"
            with patch.object(release, "KIT", kit):
                extra = kit / "runtime" / "local.txt"
                extra.write_text("test", encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "unexpected"):
                    release.build(out)
                extra.unlink()
                (kit / "gate.py").unlink()
                with self.assertRaisesRegex(ValueError, "incomplete"):
                    release.build(out)
            self.assertFalse(out.exists())

    def test_cache_gate_is_documented_for_the_same_tag_and_in_ci(self):
        root = ROOT / "plugins/webapp7"
        version = json.loads((root / "plugin.json").read_bytes())["version"]
        page = (root / "skills/webapp7/references/cache-gate.md").read_text(encoding="utf-8")
        self.assertIn("/blob/v" + version + "/cachekit/README.md", page)
        self.assertIn("gate.py verify", page)
        ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        self.assertIn("node --test tests/runtime.test.mjs", ci)
        self.assertIn("tools/build_cache_release.py --check-temp", ci)
        self.assertIn("tools/build_cache_release.py --out", ci)
        self.assertNotIn("self-hosted", ci)
