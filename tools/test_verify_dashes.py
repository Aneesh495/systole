"""Regression tests for the tracked-file typography check."""

from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest


SOURCE = Path(__file__).resolve().parents[1] / "scripts/verify_no_em_dashes.sh"


class VerifyDashesTest(unittest.TestCase):
    def test_source_archive_cannot_claim_a_successful_tracked_file_scan(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            scripts = root / "scripts"
            scripts.mkdir()
            checker = scripts / SOURCE.name
            shutil.copyfile(SOURCE, checker)
            result = subprocess.run(
                ["bash", str(checker)], cwd=root, capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
            self.assertIn("Git checkout", result.stderr)
            self.assertNotIn("Verification passed", result.stdout)

    def test_empty_git_index_is_not_a_complete_checkout(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            scripts = root / "scripts"
            scripts.mkdir()
            checker = scripts / SOURCE.name
            shutil.copyfile(SOURCE, checker)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True, timeout=10)
            result = subprocess.run(
                ["bash", str(checker)], cwd=root, capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
            self.assertIn("no tracked files", result.stderr)
            self.assertNotIn("Verification passed", result.stdout)

    def test_git_grep_failure_is_not_reported_as_no_matches(self):
        with tempfile.TemporaryDirectory() as folder:
            tool_dir = Path(folder)
            git = tool_dir / "git"
            git.write_text(
                '#!/bin/sh\nif [ "$1" = "grep" ]; then exit 128; fi\nif [ "$1" = "ls-files" ]; then echo text.txt; fi\nexit 0\n',
                encoding="utf-8",
            )
            git.chmod(0o755)
            env = dict(os.environ, PATH=f"{tool_dir}:{os.environ['PATH']}")
            result = subprocess.run(
                ["bash", str(SOURCE)], env=env, capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(result.returncode, 128, result.stdout + result.stderr)
            self.assertIn("scan failed", result.stderr)
            self.assertNotIn("Verification passed", result.stdout)

    def test_clean_scan_accepts_no_matches_and_rejects_tracked_prohibited_text(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            scripts = root / "scripts"
            scripts.mkdir()
            checker = scripts / SOURCE.name
            shutil.copyfile(SOURCE, checker)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True, timeout=10)
            file = root / "text.txt"
            file.write_text("clean text\n", encoding="utf-8")
            subprocess.run(["git", "add", "text.txt"], cwd=root, check=True, timeout=10)
            args = ["bash", str(checker)]
            clean = subprocess.run(args, cwd=root, capture_output=True, text=True, timeout=10)
            self.assertEqual(clean.returncode, 0, clean.stdout + clean.stderr)
            self.assertIn("Verification passed", clean.stdout)
            file.write_text(f"some {chr(0x2014)} prose\n", encoding="utf-8")
            dirty = subprocess.run(args, cwd=root, capture_output=True, text=True, timeout=10)
            self.assertEqual(dirty.returncode, 1, dirty.stdout + dirty.stderr)
            self.assertIn("text.txt:1", dirty.stdout)
