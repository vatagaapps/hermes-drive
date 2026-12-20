"""Install Hermes Drive from source for the current Linux user."""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile

from runtime import ROOT, architecture, payload, rclone

sys.path.insert(0, str(ROOT))
from profiles import desktop_arg


def install(home):
    prefix = home / ".local"
    app = prefix / "lib/hermes-drive"
    launcher = prefix / "bin/hermes-drive"
    desktop = prefix / "share/applications/hermes-drive.desktop"
    icon = prefix / "share/icons/hicolor/256x256/apps/hermes-drive.png"
    for path in (launcher, desktop, icon):
        path.parent.mkdir(parents=True, exist_ok=True)
    arch = architecture()
    python = app / "venv/bin/python"
    subprocess.run([sys.executable, "-m", "venv", str(app / "venv")], check=True)
    subprocess.run([python, "-m", "pip", "install", "-r", ROOT / "requirements.txt"], check=True)
    subprocess.run([python, "-c", "import PySide6.QtWidgets"], check=True)
    with tempfile.TemporaryDirectory() as cache:
        rclone(arch, Path(cache), app)
    payload(app)
    shutil.copyfile(ROOT / "licenses/rclone.txt", app / "rclone.txt")
    shutil.copyfile(ROOT / "LICENSE", app / "LICENSE")
    command = shlex.join([str(python), "-B", str(app / "main.py")])
    launcher.write_text('#!/bin/sh\nexec ' + command + ' "$@"\n')
    launcher.chmod(0o755)
    template = (ROOT / "linux/hermes-drive.desktop").read_text()
    desktop.write_text(template.replace("Exec=hermes-drive", "Exec=" + desktop_arg(str(launcher))))
    shutil.copyfile(ROOT / "linux/hermes-drive.png", icon)
    print("Start Hermes Drive from the applications menu or run", launcher)


if __name__ == "__main__":
    if not sys.platform.startswith("linux") or os.geteuid() == 0:
        raise SystemExit("Run this installer as a regular user on Linux.")
    install(Path.home())
