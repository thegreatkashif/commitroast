import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import commitroast


class RoastTests(unittest.TestCase):
    def test_demo_json_uses_no_git(self):
        out = io.StringIO()
        with patch.object(commitroast, "collect", side_effect=AssertionError), contextlib.redirect_stdout(out):
            self.assertEqual(commitroast.main(["--demo", "--json"]), 0)
        data = json.loads(out.getvalue())
        self.assertEqual(data["stats"]["commits"], 42)
        self.assertEqual(data["chaos"], 10)
        self.assertIn("career change", " ".join(data["roasts"]))

    def test_gentle_clean_and_spicy(self):
        stats = commitroast.Stats(4, 0, 0, 0)
        self.assertEqual(commitroast.roast(stats)["chaos"], 0)
        self.assertIn("responsible", " ".join(commitroast.roast(stats)["roasts"]))
        report = commitroast.roast(commitroast.Stats(2, 5, 1, 3), gentle=True)
        self.assertEqual(report["chaos"], 10)
        self.assertIn("Friday", " ".join(report["roasts"]))
        self.assertNotIn("career change", " ".join(report["roasts"]))

    def test_git_missing_is_friendly(self):
        out = io.StringIO()
        with patch.object(commitroast.subprocess, "run", side_effect=FileNotFoundError), contextlib.redirect_stderr(out):
            self.assertEqual(commitroast.main([]), 2)
        self.assertIn("--demo", out.getvalue())


class GitTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name)
        self.git("init", "-q")

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.path), "-c", "user.name=Fixture",
                        "-c", "user.email=fixture@example.invalid", *args],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def test_empty_repository(self):
        self.assertEqual(commitroast.collect(self.path), commitroast.Stats(0, 0, 0, 0))

    def test_bare_repository_reports_worktree_error(self):
        bare = self.path / "bare.git"
        self.git("init", "--bare", "-q", str(bare))
        result = subprocess.run(
            [sys.executable, str(Path(commitroast.__file__).resolve()), str(bare), "--json"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertIn("Point to a checkout", result.stderr)

    def test_git_metadata_directory_reports_worktree_error(self):
        with self.assertRaisesRegex(RuntimeError, "not a Git working tree"):
            commitroast.collect(self.path / ".git")

    def test_counts_without_reading_or_outputting_names(self):
        tracked = self.path / "fictional-private-name.txt"
        tracked.write_text("fixture", encoding="utf-8")
        self.git("add", tracked.name)
        self.git("commit", "-qm", "Fixture commit")
        self.assertEqual(commitroast.collect(self.path), commitroast.Stats(1, 0, 0, 0))
        tracked.write_text("modified", encoding="utf-8")
        self.git("add", tracked.name)
        tracked.write_text("changed again", encoding="utf-8")
        (self.path / "fictional-untracked.txt").write_text("fixture", encoding="utf-8")
        before = subprocess.check_output(["git", "-C", str(self.path), "status", "--porcelain=v1"])
        self.assertEqual(commitroast.collect(self.path), commitroast.Stats(1, 1, 1, 1))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(commitroast.main([str(self.path), "--json"]), 0)
        self.assertNotIn("fictional-private-name", out.getvalue())
        self.assertNotIn("fictional-untracked", out.getvalue())
        after = subprocess.check_output(["git", "-C", str(self.path), "status", "--porcelain=v1"])
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
