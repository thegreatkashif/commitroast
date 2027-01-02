#!/usr/bin/env python3
"""Read-only Git roasts. Your repository is safe; your pride isn't."""
import argparse
import json
import os
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

VERSION = "0.1.0"


@dataclass(frozen=True)
class Stats:
    commits: int
    staged: int
    unstaged: int
    untracked: int


def git(path, *args, allow_unborn=False):
    # A path argument must choose the checkout even when called from Git hooks.
    env = os.environ.copy()
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE",
                "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE",
                "GIT_CONFIG_COUNT", "GIT_CONFIG_PARAMETERS", "GIT_CEILING_DIRECTORIES",
                "GIT_CONFIG", "GIT_IMPLICIT_WORK_TREE", "GIT_GRAFT_FILE",
                "GIT_NO_REPLACE_OBJECTS", "GIT_REPLACE_REF_BASE", "GIT_PREFIX",
                "GIT_SHALLOW_FILE"):
        env.pop(key, None)
    # Git trace destinations can write logs even during read-only commands.
    # Disable inherited trace settings and override configured Trace2 targets.
    for key in tuple(env):
        if key.startswith("GIT_TRACE"):
            env[key] = "0"
    for key in ("GIT_TRACE2", "GIT_TRACE2_EVENT", "GIT_TRACE2_PERF"):
        env[key] = "0"
    # No shell, network operations, optional index writes, or fsmonitor hooks.
    try:
        result = subprocess.run(
            ["git", "--no-optional-locks", "-C", str(path),
             "-c", "core.fsmonitor=false", *args],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            check=False, timeout=10, env=env,
        )
    except FileNotFoundError:
        raise RuntimeError("Git isn't installed. Try --demo for a roast.") from None
    except subprocess.TimeoutExpired:
        raise RuntimeError("Git took too long. Even your repo is procrastinating.") from None
    if result.returncode:
        if allow_unborn and result.returncode == 1:
            return None
        raise RuntimeError("Couldn't read this Git repository. Try --demo.")
    return result.stdout


def collect(path):
    in_work_tree = git(path, "rev-parse", "--is-inside-work-tree")
    if in_work_tree.strip() != b"true":
        raise RuntimeError("This is not a Git working tree. Point to a checkout, or try --demo.")
    head = git(path, "rev-parse", "--verify", "--quiet", "HEAD", allow_unborn=True)
    commits = int(git(path, "rev-list", "--count", "HEAD")) if head else 0
    raw = git(path, "status", "--porcelain=v1", "-z", "--no-renames",
              "--untracked-files=normal", "--ignore-submodules=all")
    staged = unstaged = untracked = 0
    for entry in raw.split(b"\0"):
        if not entry:
            continue
        state = entry[:2]
        if state == b"??":
            untracked += 1
        elif state != b"!!":
            staged += state[0:1] != b" "
            unstaged += state[1:2] != b" "
    return Stats(commits, staged, unstaged, untracked)


def roast(stats, gentle=False):
    score = min(10, stats.unstaged + stats.untracked * 2 + stats.staged)
    lines = []
    if stats.commits == 0:
        lines.append("No commits. The repository is still in its origin story.")
    elif stats.commits == 1:
        lines.append("One commit. Nature is healing.")
    if stats.staged:
        lines.append(f"{stats.staged} staged change(s). The wedding is planned. Still waiting for the commit.")
    if stats.unstaged:
        lines.append(f"{stats.unstaged} unstaged change(s). Your working tree has commitment issues.")
    if stats.untracked:
        lines.append(f"{stats.untracked} untracked item(s). Apparently the files are freelancing.")
    if not score:
        lines.append("A clean working tree. Suspiciously responsible.")
    if score >= 8:
        lines.append("Chaos level: production on a Friday." if gentle else "Even Git is considering a career change.")
    return {"stats": asdict(stats), "chaos": score, "roasts": lines,
            "disclaimer": "A joke, not a code-quality score."}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", default=".", type=Path, help="Git working tree (default: current directory)")
    parser.add_argument("--demo", action="store_true", help="Roast fictional stats instead of reading a repository")
    parser.add_argument("--gentle", action="store_true", help="Keep the roast extra gentle")
    parser.add_argument("--json", action="store_true", help="Machine-readable comedy")
    parser.add_argument("--version", action="version", version=VERSION)
    args = parser.parse_args(argv)
    try:
        report = roast(Stats(42, 3, 5, 4) if args.demo else collect(args.path), args.gentle)
    except (RuntimeError, OSError) as error:
        print(f"commitroast: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        score = report["chaos"]
        print("COMMITROAST | Git therapy")
        print(f"Chaos meter [{('#' * score).ljust(10, '.')}] {score}/10")
        print()
        for line in report["roasts"]:
            print(f"  - {line}")
        print("\n" + report["disclaimer"])
    return 0


if __name__ == "__main__":
    try:
        status = main()
        sys.stdout.flush()
    except BrokenPipeError:
        # A pipeline consumer may exit before the report is completely written.
        # Redirect stdout so Python's shutdown flush cannot fail a second time.
        with open(os.devnull, "wb") as sink:
            os.dup2(sink.fileno(), sys.stdout.fileno())
        status = 1
    raise SystemExit(status)
