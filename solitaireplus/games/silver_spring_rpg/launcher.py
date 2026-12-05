"""Isolated RPG entry point for development and packaged builds."""
import os
import runpy
import subprocess
import sys
from solitaireplus.app.paths import root


def launch_command():
    if getattr(sys, "frozen", False):
        return [sys.executable, "--silver-spring-rpg"]
    return [sys.executable, str(root() / "main.py"), "--silver-spring-rpg"]


def profile_scope(slot, guest=False):
    if guest or slot is None:
        return "guest"
    if type(slot) is not int or not 1 <= slot <= 5:
        raise ValueError("Invalid profile slot")
    return f"profile_{slot}"


def launch(scope="shared", guest_dir=None):
    env = os.environ.copy()
    env["SOLITAIRE_RPG_SAVE_SCOPE"] = scope
    env.pop("SOLITAIRE_RPG_GUEST_DIR", None)
    if scope == "guest":
        if guest_dir is None:
            raise ValueError("Guest directory required")
        env["SOLITAIRE_RPG_GUEST_DIR"] = str(guest_dir)
    if getattr(sys, "frozen", False):
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return subprocess.Popen(launch_command(), cwd=str(root()), env=env)


def run_child():
    # Only the isolated child imports the legacy game and patches builtins.
    if "--rpg-selftest" in sys.argv:
        from .release_check import run_startup_check
        return run_startup_check()
    sys.argv = [sys.argv[0], "--pygame"]
    runpy.run_module("solitaireplus.games.silver_spring_rpg.main", run_name="__main__")


def main():
    return launch().wait()


if __name__ == "__main__":
    raise SystemExit(main())
