"""Only synthetic fixtures; no real user directories or cleanup actions."""

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "scan.py"
spec = importlib.util.spec_from_file_location("slim_scan", SCRIPT)
scanner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scanner)


class ScanTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="01-slim-test-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()

    def file(self, name, content=b"x"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path

    def snapshot(self):
        return {str(p.relative_to(self.root)): (
            p.lstat().st_mode, p.lstat().st_mtime_ns,
            hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None)
            for p in self.root.rglob("*")}

    def test_inventory_leaves_names_contents_modes_and_mtimes_unchanged(self):
        self.file("说明/重要资料.md", b"irreplaceable")
        self.file("build/source.txt", b"actual source")
        (self.root / "empty").mkdir()
        before = self.snapshot()
        report = scanner.scan(self.root)
        self.assertEqual(before, self.snapshot())
        self.assertEqual(report["logical_bytes_counted"], 26)
        self.assertEqual(report["files_counted"], 2)
        self.assertEqual(report["empty_directories"], ["empty"])
        self.assertEqual(report["artifact_candidates"], [])
        self.assertTrue(report["coverage"]["enumeration_complete"])

    def test_artifact_hints_require_regular_project_marker_in_same_parent(self):
        self.file("node/package.json", b"{}")
        self.file("node/node_modules/pkg/index.js", b"local patch")
        self.file("rust/Cargo.toml", b"[package]")
        self.file("rust/target/output", b"binary")
        self.file("other/node_modules/unique.txt", b"retain")
        (self.root / "fake/package.json").mkdir(parents=True)
        self.file("fake/node_modules/retain", b"retain")
        report = scanner.scan(self.root)
        hints = report["artifact_candidates"]
        self.assertEqual({h["path"] for h in hints}, {"node/node_modules", "rust/target"})
        self.assertTrue(all(h["requires_review"] for h in hints))
        self.assertTrue((self.root / "node/node_modules/pkg/index.js").exists())

    def test_hardlinks_are_counted_once(self):
        original = self.file("original", b"shared bytes")
        try:
            os.link(original, self.root / "alias")
        except OSError as exc:
            self.skipTest(str(exc))
        report = scanner.scan(self.root)
        self.assertEqual(report["logical_bytes_counted"], 12)
        self.assertEqual(report["hardlink_aliases_not_counted"], 1)
        self.assertEqual(report["files_counted"], 1)

    def test_symlinks_do_not_escape_scope_or_double_count(self):
        self.file("real/data", b"data")
        try:
            (self.root / "alias").symlink_to(self.root / "real", target_is_directory=True)
            (self.root / "outside").symlink_to(self.root.parent, target_is_directory=True)
            (self.root / "broken").symlink_to(self.root / "missing")
        except OSError as exc:
            self.skipTest(str(exc))
        report = scanner.scan(self.root)
        self.assertEqual(report["logical_bytes_counted"], 4)
        self.assertEqual(report["skipped"]["link"], 3)
        with self.assertRaises(ValueError):
            scanner.scan(self.root / "alias")

    def test_protected_directories_are_not_enumerated(self):
        self.file(".git/objects/data", b"git history")
        self.file(".ssh/key", b"credential")
        self.file("private/notes", b"private")
        self.file(".private/notes", b"private")
        self.file("keep", b"ok")
        report = scanner.scan(self.root)
        self.assertEqual(report["logical_bytes_counted"], 2)
        self.assertEqual(report["skipped"]["protected"], 4)
        with self.assertRaises(ValueError):
            scanner.scan(self.root / ".ssh")

    def test_glob_exclusions_and_unusual_names(self):
        self.file("中文 空格/资料';$().md", b"keep")
        self.file("exports/old.bin", b"skip")
        report = scanner.scan(self.root, excludes=("exports",))
        self.assertEqual(report["logical_bytes_counted"], 4)
        self.assertEqual(report["skipped"]["excluded"], 1)
        self.assertIn("中文 空格", report["largest_files"][0]["path"])

    def test_limit_marks_partial_result(self):
        for number in range(8):
            self.file("file-" + str(number))
        report = scanner.scan(self.root, max_entries=3)
        self.assertEqual(report["coverage"]["entries_visited"], 3)
        self.assertTrue(report["coverage"]["entry_limit_reached"])
        self.assertFalse(report["coverage"]["enumeration_complete"])

    def test_permission_failure_is_explicit_and_siblings_still_count(self):
        denied = self.file("denied/data", b"not counted").parent
        self.file("keep", b"ok")
        real_scandir = os.scandir

        def access(path):
            if Path(path) == denied:
                raise PermissionError("synthetic denied directory")
            return real_scandir(path)

        with patch.object(scanner.os, "scandir", side_effect=access):
            report = scanner.scan(self.root)
        self.assertEqual(report["logical_bytes_counted"], 2)
        self.assertEqual(report["error_count"], 1)
        self.assertEqual(report["errors"][0]["reason"], "PermissionError")
        self.assertFalse(report["coverage"]["enumeration_complete"])
        self.assertNotIn("denied", report["empty_directories"])

    def test_platform_attributes_are_filtered_without_opening_files(self):
        self.assertEqual(scanner.skip_kind(SimpleNamespace(
            st_mode=stat.S_IFDIR, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)), "reparse_point")
        self.assertEqual(scanner.skip_kind(SimpleNamespace(
            st_mode=stat.S_IFREG, st_file_attributes=stat.FILE_ATTRIBUTE_OFFLINE)), "offline")
        self.assertEqual(scanner.skip_kind(SimpleNamespace(
            st_mode=stat.S_IFREG, st_flags=0x40000000)), "dataless")

    def test_nested_mount_is_skipped(self):
        mounted = self.file("mounted/data", b"outside filesystem").parent
        self.file("keep", b"ok")
        with patch.object(scanner.os.path, "ismount", side_effect=lambda p: Path(p) == mounted):
            report = scanner.scan(self.root)
        self.assertEqual(report["logical_bytes_counted"], 2)
        self.assertEqual(report["skipped"]["filesystem_boundary"], 1)

    def test_invalid_input_and_json_cli(self):
        self.file("重要.txt", b"ok")
        success = subprocess.run([sys.executable, "-B", str(SCRIPT), str(self.root)],
                                 capture_output=True, text=True)
        self.assertEqual(success.returncode, 0)
        self.assertEqual(json.loads(success.stdout)["files_counted"], 1)
        failure = subprocess.run([sys.executable, "-B", str(SCRIPT), str(self.root / "missing")],
                                 capture_output=True, text=True)
        self.assertEqual(failure.returncode, 2)
        self.assertEqual(json.loads(failure.stderr)["error"], "FileNotFoundError")
        with self.assertRaises(ValueError):
            scanner.scan(self.root, max_entries=0)


if __name__ == "__main__":
    unittest.main()
