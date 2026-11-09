"""Update the app from GitHub through the web page.

Your settings (config.json), fonts, logo.png and icons/*.png are not tracked
by git, so updating never touches them.
"""
import logging
import os
import subprocess
import sys
import threading

log = logging.getLogger(__name__)
APP_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_REPO = "https://github.com/pootsounds/portal-calendar.git"
DEFAULT_BRANCH = "main"

_lock = threading.Lock()
state = {"checked": False, "behind": 0, "commits": [], "error": "", "updating": False}


def _git(*args, timeout=60):
    result = subprocess.run(["git", *args], cwd=APP_DIR, capture_output=True, text=True, timeout=timeout)
    if result.returncode != 0:
        raise RuntimeError((result.stderr or result.stdout).strip().splitlines()[-1] if
                           (result.stderr or result.stdout).strip() else f"git {args[0]} failed")
    return result.stdout.strip()


def is_checkout():
    return os.path.isdir(os.path.join(APP_DIR, ".git"))


def current_version():
    if not is_checkout():
        return "not linked to GitHub yet"
    try:
        return _git("log", "-1", "--format=%h, %cd", "--date=format:%d %b %Y %H:%M")
    except Exception:
        return "unknown"


def _ensure_remote(repo):
    if not is_checkout():
        _git("init", "-q")
    remotes = _git("remote").split()
    if "origin" in remotes:
        _git("remote", "set-url", "origin", repo)
    else:
        _git("remote", "add", "origin", repo)


def check(repo, branch):
    with _lock:
        state.update(error="", checked=False)
        try:
            _ensure_remote(repo)
            _git("fetch", "-q", "origin", branch, timeout=120)
            remote = f"origin/{branch}"
            if _has_head():
                behind = int(_git("rev-list", "--count", f"HEAD..{remote}"))
                commits = _git("log", "--format=%s", f"HEAD..{remote}").splitlines() if behind else []
            else:  # copied from the SD card, never updated yet
                behind = 1
                commits = ["Link this folder to GitHub and install the latest version"]
            state.update(checked=True, behind=behind, commits=commits[:15])
        except Exception as exc:
            log.exception("Update check failed")
            state["error"] = _friendly(exc)
        return dict(state)


def _has_head():
    try:
        _git("rev-parse", "--verify", "-q", "HEAD", timeout=10)
        return True
    except Exception:
        return False


def apply(repo, branch):
    """Fetch, switch files to the GitHub version, install requirements, restart."""
    with _lock:
        state.update(error="", updating=True)
        try:
            _ensure_remote(repo)
            _git("fetch", "-q", "origin", branch, timeout=120)
            # Overwrites tracked files only; ignored files (settings, art) are kept.
            _git("checkout", "-q", "-B", branch, f"origin/{branch}")
            _git("reset", "-q", "--hard", f"origin/{branch}")
            subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r",
                            os.path.join(APP_DIR, "requirements.txt")], cwd=APP_DIR, timeout=900)
        except Exception as exc:
            log.exception("Update failed")
            state.update(error=_friendly(exc), updating=False)
            return False
        state.update(behind=0, commits=[], checked=True)
    # Exit with an error code so systemd (Restart=on-failure) starts the new version.
    log.info("Update installed, restarting")
    threading.Timer(2.0, lambda: os._exit(3)).start()
    return True


def _friendly(exc):
    msg = str(exc)
    if isinstance(exc, FileNotFoundError):
        return "git is not installed on the Pi. Run: sudo apt install git"
    if "Could not resolve host" in msg or "unable to access" in msg:
        return "Couldn't reach GitHub. Check the Pi's internet connection."
    if "not found" in msg.lower() or "couldn't find remote ref" in msg:
        return "Repository or branch not found. Check the GitHub address in Updates."
    if "dubious ownership" in msg:
        return "git refused the folder (ownership). Run install.sh again as your normal user."
    return msg[:200]
