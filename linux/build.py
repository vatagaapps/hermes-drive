"""Build Linux packages with nFPM from a Linux or macOS host."""
import hashlib
import os
import tempfile
from pathlib import Path
import re
import subprocess
import sys
from string import Template
import tarfile

from runtime import DIGESTS, ROOT, payload, rclone

version = sys.argv[1] if len(sys.argv) == 2 else "0.6.0-rc.17"
if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:-rc\.[1-9][0-9]*)?", version):
    raise SystemExit("Expected MAJOR.MINOR.PATCH[-rc.N]")
package_version = version.replace("-rc.", "~rc.")
os.chdir(ROOT)
out = ROOT / "dist" / "linux"
if "-rc." in version:
    out = out / version
out.mkdir(parents=True, exist_ok=True)
tools = ROOT / "build/linux-tools"
tools.mkdir(parents=True, exist_ok=True)
stage = tempfile.TemporaryDirectory(dir=tools)
payload(Path(stage.name))
for item in [Path(stage.name), *Path(stage.name).rglob("*")]:
    item.chmod(0o755 if item.is_dir() else 0o644)
assets = []
for arch in DIGESTS:
    rclone(arch, tools, tools / arch)
    config = tools / (arch + ".yaml")
    config.write_text(Template((ROOT / "linux/package.yaml").read_text()).substitute(ARCH=arch, VERSION=package_version, STAGE=stage.name))
    for kind in ("deb", "rpm"):
        cpu = {"amd64": "x86_64", "arm64": "aarch64"}[arch] if kind == "rpm" else arch
        asset = out / f"hermes-drive-{version}-1.{cpu}.{kind}"
        subprocess.run(["nfpm", "package", "--config", str(config),
                        "--packager", kind, "--target", str(asset)],
                       check=True, env=dict(os.environ, VERSION=package_version, ARCH=arch))
        assets.append(asset)
stage.cleanup()
base = f"hermes-drive-{version}"
source = out / f"{base}.tar.gz"
with tarfile.open(source, "w:gz") as tar:
    for name in ["linux", "locales", "licenses", "LICENSE", "README.md", "requirements.txt",
                 "volumes.swift", *sorted(p.name for p in ROOT.glob("*.py"))]:
        tar.add(ROOT / name, arcname=base + "/" + name,
                filter=lambda item: None if Path(item.name).name in ("__pycache__", ".DS_Store") else item)
assets.append(source)
lines = []
for asset in assets:
    line = hashlib.sha256(asset.read_bytes()).hexdigest() + "  " + asset.name + "\n"
    (out / (asset.name + ".sha256")).write_text(line)
    lines.append(line)
(out / "SHA256SUMS").write_text("".join(lines))
