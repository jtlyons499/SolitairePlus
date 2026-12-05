"""Run the packaged RPG startup check with a hard timeout and isolated data."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", type=Path, required=True)
    args = parser.parse_args()
    exe = args.exe.resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="ssr-release-") as directory:
        report = Path(directory) / "report.txt"
        env = dict(os.environ, LOCALAPPDATA=directory, SDL_VIDEODRIVER="dummy",
                   SDL_AUDIODRIVER="dummy", SOLITAIRE_RPG_SELFTEST_REPORT=str(report),
                   PYINSTALLER_RESET_ENVIRONMENT="1")
        result = subprocess.run([str(exe), "--silver-spring-rpg", "--rpg-selftest"],
                                cwd=directory, env=env, timeout=120)
        text = report.read_text(encoding="utf-8") if report.is_file() else "FAILED: no RPG startup report"
        print(text)
        return int(result.returncode != 0 or not text.startswith("PASSED:"))


if __name__ == "__main__":
    raise SystemExit(main())
