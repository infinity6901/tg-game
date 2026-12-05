"""Admin self-update: fast-forward from the repo, check the new code starts, else roll back."""
import os
import signal
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FLAG = ROOT / ".restart"
NOTICE = ROOT / ".updated"  # who to tell once the new version is up


def _run(*cmd, timeout=120):
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}  # never hang on a password prompt
    return subprocess.run(cmd, cwd=ROOT, env=env, timeout=timeout, check=True,
                          capture_output=True, text=True).stdout.strip()


def _git(*args):
    return _run("git", *args)


def _install():
    _run(sys.executable, "-m", "pip", "install", "-q", "-r", "requirements.txt", timeout=600)


def update():
    """Blocking. Returns (changed, message)."""
    if _git("status", "--porcelain", "--untracked-files=no"):
        return False, "Update refused: tracked files were edited on this machine."
    old = _git("rev-parse", "HEAD")
    _git("pull", "--ff-only")
    new = _git("rev-parse", "HEAD")
    if new == old:
        return False, "Already up to date."
    deps = bool(_git("diff", "--name-only", old, new, "--", "requirements.txt"))
    sql = _git("diff", "--name-only", old, new, "--", "sql")
    try:
        if deps:
            _install()
        _run(sys.executable, "-c", "import app.main")
    except Exception:
        _git("reset", "--hard", old)
        if deps:
            _install()
        return False, "Update failed its startup check and was rolled back."
    note = f"\nSQL changed, apply it by hand: {sql}" if sql else ""
    return True, f"Updated {old[:7]} -> {new[:7]}.{note}"


def take_notice():
    """Returns (chat_id, version) once after an update restart, else None."""
    try:
        chat_id, version = NOTICE.read_text(encoding="utf-8").split()
        NOTICE.unlink()
        return int(chat_id), version
    except (OSError, ValueError):
        return None


def supervised():
    return os.getenv("NEEL_SUPERVISED") == "1"


def restart(chat_id):
    """Ask uvicorn to shut down; run.bat / run.sh sees the flag and starts it again."""
    NOTICE.write_text(f"{chat_id} {_git('rev-parse', '--short', 'HEAD')}", encoding="utf-8")
    FLAG.touch()
    signal.raise_signal(signal.SIGINT)
