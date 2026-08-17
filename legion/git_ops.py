#!/usr/bin/env python3
"""Commit and push the generated site data — the same auto-deploy XLALIGA uses.

Only the derived files are pushed (`site/data/`), never the raw scrapes: those are
git-ignored, run to hundreds of megabytes a season, and are reproducible from the
scraper. Needs `GIT_TOKEN` in `.env` (a GitHub PAT with `repo` scope); without it the
function reports what it would have done and returns False rather than failing a run.

    py legion/git_ops.py -m "refresh 2026-27"
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
REPO_URL = "https://github.com/RShiri/Ligyonerim.git"
BRANCH = os.environ.get("LEGION_BRANCH", "main")


def _env():
    try:
        from dotenv import load_dotenv
        load_dotenv(os.path.join(ROOT, ".env"))
    except ImportError:
        pass                      # python-dotenv is optional; env vars still work
    return os.environ.get("GIT_TOKEN")


def _run(args, **kw):
    return subprocess.run(args, cwd=ROOT, capture_output=True, text=True, **kw)


def push(message="refresh site data"):
    token = _env()
    st = _run(["git", "status", "--porcelain", "site/data"])
    if not st.stdout.strip():
        print("nothing to publish — site/data is unchanged")
        return True
    _run(["git", "add", "site/data"])
    cm = _run(["git", "commit", "-m", message])
    if cm.returncode and "nothing to commit" not in (cm.stdout + cm.stderr):
        print(cm.stdout + cm.stderr)
        return False
    if not token:
        print("committed locally. GIT_TOKEN not set, so nothing was pushed —\n"
              "  set it in .env (copy .env.template) or push by hand.")
        return False
    url = REPO_URL.replace("https://", f"https://{token}@")
    pr = _run(["git", "push", url, f"HEAD:{BRANCH}"])
    ok = pr.returncode == 0
    print("pushed" if ok else (pr.stdout + pr.stderr))
    return ok


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("-m", "--message", default="refresh site data")
    sys.exit(0 if push(ap.parse_args().message) else 1)
