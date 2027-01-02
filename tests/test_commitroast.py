import contextlib
import io
import json
import os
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

    def test_cli_closed_output_pipe_does_not_print_traceback(self):
        for mode in ([], ["--json"]):
            for buffering in ([], ["-u"]):
                with self.subTest(mode=mode, buffering=buffering):
                    reader, writer = os.pipe()
                    os.close(reader)
                    try:
                        result = subprocess.run(
                            [sys.executable, *buffering, str(Path(commitroast.__file__).resolve()),
                             "--demo", *mode],
                            stdout=writer, stderr=subprocess.PIPE, check=False,
                        )
                    finally:
                        os.close(writer)
                    self.assertEqual(result.returncode, 1)
                    self.assertEqual(result.stderr, b"")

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

    def test_explicit_path_wins_over_inherited_git_environment(self):
        other = self.path / "alternate"
        self.git("init", "-q", str(other))
        (other / "tracked.txt").write_text("fixture", encoding="utf-8")
        self.git("-C", str(other), "add", "tracked.txt")
        self.git("-C", str(other), "commit", "-qm", "Fixture")
        result = subprocess.run(
            [sys.executable, str(Path(commitroast.__file__).resolve()),
             str(self.path), "--json"],
            capture_output=True, text=True, check=False,
            env={**os.environ, "GIT_DIR": str(other / ".git"),
                 "GIT_WORK_TREE": str(other), "GIT_INDEX_FILE": str(other / ".git" / "index")},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["stats"],
                         {"commits": 0, "staged": 0, "unstaged": 0, "untracked": 1})

    def test_checkout_discovery_ignores_inherited_git_config_and_ceiling(self):
        nested = self.path / "nested"
        nested.mkdir()
        (nested / "fixture.txt").write_text("fixture", encoding="utf-8")
        for overrides in ({"GIT_CONFIG_COUNT": "not-a-number"},
                          {"GIT_CEILING_DIRECTORIES": str(self.path)},
                          {"GIT_CONFIG_PARAMETERS": "malformed"}):
            with self.subTest(overrides=overrides):
                result = subprocess.run(
                    [sys.executable, str(Path(commitroast.__file__).resolve()),
                     str(nested), "--json"], capture_output=True, text=True,
                    check=False, env={**os.environ, **overrides},
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(result.stdout)["stats"],
                                 {"commits": 0, "staged": 0, "unstaged": 0, "untracked": 1})

    def test_inherited_history_overrides_do_not_change_commit_count(self):
        for i in range(3):
            self.git("commit", "--allow-empty", "-qm", f"Fixture {i}")
        head = subprocess.check_output(
            ["git", "-C", str(self.path), "rev-parse", "HEAD"], text=True,
        )
        with tempfile.TemporaryDirectory() as inherited:
            boundary = Path(inherited) / "boundary"
            boundary.write_text(head, encoding="ascii")
            for key in ("GIT_SHALLOW_FILE", "GIT_GRAFT_FILE"):
                with self.subTest(key=key):
                    result = subprocess.run(
                        [sys.executable, str(Path(commitroast.__file__).resolve()),
                         str(self.path), "--json"],
                        capture_output=True, text=True, check=False,
                        env={**os.environ, key: str(boundary)},
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(json.loads(result.stdout)["stats"]["commits"], 3)

    def test_inherited_git_trace_destinations_do_not_create_logs(self):
        tracked = self.path / "fictional-private-file.txt"
        tracked.write_text("fixture", encoding="utf-8")
        with tempfile.TemporaryDirectory() as destination:
            traces = Path(destination)
            env = {**os.environ, **{
                key: str(traces / key)
                for key in ("GIT_TRACE", "GIT_TRACE_SETUP", "GIT_TRACE_PERFORMANCE",
                            "GIT_TRACE2", "GIT_TRACE2_EVENT", "GIT_TRACE2_PERF")
            }}
            result = subprocess.run(
                [sys.executable, str(Path(commitroast.__file__).resolve()),
                 str(self.path), "--json"], capture_output=True, text=True,
                check=False, env=env,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["stats"],
                             {"commits": 0, "staged": 0, "unstaged": 0, "untracked": 1})
            self.assertEqual(list(traces.iterdir()), [])

    def test_git_trace2_configured_target_is_disabled(self):
        with tempfile.TemporaryDirectory() as destination:
            config = Path(destination) / "gitconfig"
            target = Path(destination) / "event.log"
            self.git("config", "--file", str(config), "trace2.eventTarget", str(target))
            env = {key: value for key, value in os.environ.items()
                   if not key.startswith("GIT_TRACE")}
            env["GIT_CONFIG_GLOBAL"] = str(config)
            result = subprocess.run(
                [sys.executable, str(Path(commitroast.__file__).resolve()),
                 str(self.path), "--json"], capture_output=True, text=True,
                check=False, env=env,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["stats"],
                             {"commits": 0, "staged": 0, "unstaged": 0, "untracked": 0})
            self.assertFalse(target.exists())

    def test_real_shallow_checkout_still_counts_visible_history(self):
        for i in range(3):
            self.git("commit", "--allow-empty", "-qm", f"Fixture {i}")
        with tempfile.TemporaryDirectory() as destination:
            clone = Path(destination) / "shallow"
            self.git("clone", "-q", "--depth=1", self.path.as_uri(), str(clone))
            self.assertEqual(commitroast.collect(clone), commitroast.Stats(1, 0, 0, 0))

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
