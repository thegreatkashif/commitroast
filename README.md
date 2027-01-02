# CommitRoast

**Your repository is safe. Your pride isn't.**

A dependency-free, offline Git roaster. It turns your working-tree statistics into ridiculous developer jokes. No AI, no uploads, no actual judgment.

## Try it

```sh
git clone https://github.com/thegreatkashif/commitroast.git
cd commitroast
python commitroast.py --demo
```

```text
COMMITROAST | Git therapy
Chaos meter [##########] 10/10

  - 3 staged change(s). The wedding is planned. Still waiting for the commit.
  - 5 unstaged change(s). Your working tree has commitment issues.
  - 4 untracked item(s). Apparently the files are freelancing.
  - Even Git is considering a career change.

A joke, not a code-quality score.
```

## Roast an actual repo

```sh
python commitroast.py /path/to/repository
python commitroast.py /path/to/repository --gentle
python commitroast.py /path/to/repository --json
```

Use Python 3.12 or 3.14 (tested in CI) and Git for real repositories. Demo mode needs only Python. Point CommitRoast at a checkout (including its subdirectories), not a bare repository or `.git` metadata directory. Repository-specific Git environment overrides (such as `GIT_DIR`, `GIT_INDEX_FILE`, injected configuration, history boundaries and discovery ceilings inherited from hooks) are ignored, so the supplied path determines which repository is roasted. The chaos score is a playful formula based on staged changes, unstaged changes and untracked items, capped at 10. Untracked directories may be counted as one item; no submodule inspection.

Read-only Git commands count status entries and visible commits on the current branch, including when the checkout itself is shallow. Inherited Git tracing is disabled, including Trace2 targets, to avoid creating diagnostic logs during a roast. No file contents, names, commit messages, identities or remote URLs appear in the report. The tool does not create commits, edit files, contact GitHub, or send data anywhere. It is deliberately not a real code-quality score.

## Tests

```sh
python -m unittest discover -s tests -v
```

MIT licensed. Roast responsibly.
