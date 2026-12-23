"""Exercise the standalone release CLI against isolated plugin trees."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]


class ReleasePolicyTests(unittest.TestCase):
    def setUp(self):
        tree = tempfile.TemporaryDirectory()
        self.addCleanup(tree.cleanup)
        self.base = Path(tree.name)
        self.repo = self.base / "fixture repo"
        self.plugin = self.repo / "plugins/webapp7"
        self.script = self.repo / "tools/build_release_zip.py"
        self.script.parent.mkdir(parents=True)
        shutil.copyfile(ROOT / "tools/build_release_zip.py", self.script)
        shutil.copytree(ROOT / "plugins/webapp7", self.plugin, symlinks=True)
        self.out = self.base / "release"

    def run_cli(self, *options):
        return subprocess.run(
            [sys.executable, "-B", str(self.script), *map(str, options)],
            cwd=self.base, capture_output=True, text=True, timeout=20,
            env={key: value for key, value in os.environ.items() if key != "SOURCE_DATE_EPOCH"},
        )

    def assert_rejected(self, reason):
        before = {p.name: p.read_bytes() for p in self.out.glob("*")}
        for options in (("--out", self.out), ("--check-temp",)):
            with self.subTest(mode=options[0]):
                result = self.run_cli(*options)
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertIn(reason, result.stderr)
                self.assertEqual({p.name: p.read_bytes() for p in self.out.glob("*")}, before)

    def test_exact_payload_digest_and_repeatable_build(self):
        version = json.loads((self.plugin / "plugin.json").read_bytes())["version"]
        name = f"webapp7-plugin-{version}.zip"
        result = self.run_cli("--out", self.out)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = (self.out / name).read_bytes()
        self.assertEqual(
            (self.out / "SHA256SUMS.txt").read_bytes(),
            f"{hashlib.sha256(data).hexdigest()}  {name}\n".encode(),
        )
        with zipfile.ZipFile(self.out / name) as archive:
            names = archive.namelist()
            self.assertEqual(len(names), 14)
            self.assertEqual(names, sorted(set(names)))
            for entry in names:
                self.assertTrue(entry.startswith("webapp7/"))
                self.assertEqual(archive.read(entry), (self.plugin.parent / entry).read_bytes())
            # Nothing in the file depends on the computer that made it.
            for info in archive.infolist():
                self.assertEqual((info.date_time, info.compress_type, info.create_system, info.external_attr >> 16),
                                 ((2026, 12, 23, 0, 0, 0), zipfile.ZIP_STORED, 3, 0o100644), info.filename)
        result = self.run_cli("--out", self.out)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.out / name).read_bytes(), data)

    def test_extra_and_missing_files_leave_existing_artifacts_untouched(self):
        result = self.run_cli("--out", self.out)
        self.assertEqual(result.returncode, 0, result.stderr)
        extra = self.plugin / "skills/webapp7/.local-note"
        extra.write_text("not for distribution", encoding="utf-8")
        self.assert_rejected("unexpected plugin entry")
        extra.unlink()
        (self.plugin / "assets/icon.png").unlink()
        self.assert_rejected("missing plugin files: assets/icon.png")

    def test_unexpected_directory_even_cache_is_rejected(self):
        (self.plugin / "__pycache__").mkdir()
        self.assert_rejected("unexpected plugin entry")

    def test_linked_manifest_is_rejected_before_parsing(self):
        manifest = self.plugin / "plugin.json"
        manifest.unlink()
        outside = self.base / "outside.json"
        outside.write_text("invalid JSON must never be read", encoding="utf-8")
        os.link(outside, manifest)
        self.assert_rejected("unlinked regular file")
        if os.name != "nt":
            manifest.unlink()
            manifest.symlink_to(outside)
            self.assert_rejected("linked path")

    def test_linked_directories_including_plugin_root_are_rejected(self):
        for directory in (self.plugin / "skills", self.plugin, self.plugin.parent):
            with self.subTest(directory=directory.name):
                moved = self.base / directory.name
                directory.rename(moved)
                if os.name == "nt":
                    # A junction requires no Windows developer mode privilege.
                    subprocess.run(
                        ["cmd.exe", "/d", "/c", "mklink", "/J", str(directory), str(moved)],
                        check=True, capture_output=True, timeout=10,
                    )
                else:
                    directory.symlink_to(moved, target_is_directory=True)
                try:
                    self.assert_rejected("linked path")
                finally:
                    if os.name == "nt":
                        directory.rmdir()
                    else:
                        directory.unlink()
                    moved.rename(directory)

    def test_invalid_manifest_version_cannot_set_a_path(self):
        (self.plugin / "plugin.json").write_text('{"version":"1/../../other"}', encoding="utf-8")
        self.assert_rejected("invalid plugin version")
        self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
