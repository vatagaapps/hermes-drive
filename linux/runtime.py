"""Shared payload builder for Linux packages and per-user source installs."""
import hashlib
import platform
from pathlib import Path
import shutil
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
FILES = ("main.py", "appearance.py", "language.py", "profiles.py", "servers.py", "drive.py",
         "cloud.py", "portal_auth.py", "session_store.py")
DIGESTS = {
    "amd64": "7d69057e69385f6514a9684c7eaa424d972096b130284bb34dd967c4ed4f9dad",
    "arm64": "1b08be34622f1f9bb9b069a85d036bba822b690790215c18a9418dbaf19505fe",
}


def architecture():
    return {"x86_64": "amd64", "aarch64": "arm64", "arm64": "arm64"}[platform.machine()]


def payload(destination):
    destination.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        shutil.copyfile(ROOT / name, destination / name)
    shutil.copytree(ROOT / "locales", destination / "locales", dirs_exist_ok=True)


def rclone(arch, cache, destination):
    cache.mkdir(parents=True, exist_ok=True)
    name = f"rclone-v1.70.3-linux-{arch}"
    archive = cache / (name + ".zip")
    if not archive.exists():
        part = archive.with_suffix(".part")
        sources = ("https://github.com/rclone/rclone/releases/download/v1.70.3/",
                   "https://downloads.rclone.org/v1.70.3/")
        for source in sources:
            try:
                urllib.request.urlretrieve(source + archive.name, part)
                break
            except OSError:
                if source == sources[-1]:
                    raise
        part.replace(archive)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != DIGESTS[arch]:
        raise ValueError(f"SHA-256 mismatch: {archive}")
    destination.mkdir(parents=True, exist_ok=True)
    tmp = destination / "rclone.new"
    with zipfile.ZipFile(archive) as z, z.open(name + "/rclone") as src, tmp.open("wb") as out:
        shutil.copyfileobj(src, out)
    tmp.chmod(0o755)
    tmp.replace(destination / "rclone")
