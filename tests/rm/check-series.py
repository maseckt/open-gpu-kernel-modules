"""Replay driver commits in an isolated index and check changed RM sources."""
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile

BASE = "f6913565e860631c94879f463d0f3e0a7e7da9e2"
PATHS = ("src", "kernel-open")


def git(*args, **kwargs):
    return subprocess.check_output(["git", *args], **kwargs)


def replay(target):
    # First-parent diffs include the conflict resolution of each merge once.
    commits = git("rev-list", "--reverse", "--first-parent", f"{BASE}..HEAD",
                  "--", *PATHS).decode().splitlines()
    if not commits:
        sys.exit("No driver changes found")
    with tempfile.TemporaryDirectory() as work:
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(work) / "index"))
        git("read-tree", target, env=env)
        for commit in commits:
            print("Applying", commit, flush=True)
            delta = git("diff", "--binary", "--no-renames", commit + "^",
                        commit, "--", *PATHS)
            git("apply", "--cached", "--whitespace=nowarn", env=env, input=delta)
        if target == BASE:
            git("diff", "--cached", "--exit-code", "HEAD", "--", *PATHS, env=env)
    print(f"Replayed {len(commits)} driver commits on {target}", flush=True)


def syntax():
    rm = Path("src/nvidia").resolve()
    make = (rm / "Makefile").read_text()
    make = make.replace("$(SRC_COMMON)", "../common").replace("$(MBEDTLS_VERSION)", "3.6.2")
    make = make.replace("$(CONDITIONAL_CFLAGS)", "")
    flags = shlex.split(" ".join(re.findall(r"^CFLAGS \+= (.*)", make, re.M)))
    paths = git("diff", "--name-only", "-z", "--diff-filter=ACMRT", BASE,
                "HEAD", "--", "src/nvidia").decode().split("\0")
    sources = [Path(p).resolve() for p in paths if p.endswith(".c")]
    if not flags or not sources:
        sys.exit("Missing RM compiler flags or source files")
    for cc in ("gcc", "clang"):
        subprocess.run([cc, "-fsyntax-only", *flags, *sources], cwd=rm, check=True)
        print(f"{cc}: checked {len(sources)} RM sources", flush=True)


if __name__ == "__main__":
    git("merge-base", "--is-ancestor", BASE, "HEAD")
    if len(sys.argv) == 1:
        replay(BASE)
        syntax()
    elif len(sys.argv) == 2 and re.fullmatch(r"[0-9]+(?:\.[0-9]+){1,3}", sys.argv[1]):
        git("fetch", "--no-tags", "https://github.com/NVIDIA/open-gpu-kernel-modules.git",
            "refs/tags/" + sys.argv[1])
        replay(git("rev-parse", "FETCH_HEAD^{commit}").decode().strip())
    else:
        sys.exit("Usage: python3 tests/rm/check-series.py [numeric NVIDIA tag]")
