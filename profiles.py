from language import LANGUAGES, tr
import json
import os
from pathlib import Path
import plistlib
import sys
import tempfile
from uuid import uuid4

LINUX = sys.platform.startswith("linux")
if LINUX:
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    AGENT = config / "autostart/hermes-drive.desktop"
else:
    AGENT = Path.home() / "Library/LaunchAgents/app.hermesdrive.desktop.plist"


def desktop_arg(value):
    # Escape both the Desktop Entry string layer and the Exec argument layer.
    import re
    if "\n" in value or "\r" in value:
        raise ValueError("Invalid desktop entry path")
    value = re.sub(r'(["`$\\])', r'\\\1', value)
    return '"' + value.replace("\\", "\\\\").replace("%", "%%") + '"'



def atomic(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
    os.replace(f.name, path)


def login_item(enabled):
    if not enabled:
        AGENT.unlink(missing_ok=True)
        return
    if LINUX:
        script = str(Path(__file__).resolve().with_name("main.py"))
        command = desktop_arg(sys.executable) + " -B " + desktop_arg(script)
        entry = "[Desktop Entry]\nType=Application\nName=Hermes Drive\nExec=" + command + "\n"
        atomic(AGENT, entry.encode())
        return
    if getattr(sys, "frozen", False):
        bundle = next(p for p in Path(sys.executable).parents if p.suffix == ".app")
        args = ["/usr/bin/open", str(bundle)]
    else:
        args = [sys.executable, str(Path(__file__).with_name("main.py").absolute())]
    atomic(AGENT, plistlib.dumps(dict(Label="app.hermesdrive.desktop", ProgramArguments=args,
                                      RunAtLoad=True, LimitLoadToSessionType="Aqua")))


class Profiles:
    def __init__(self, path):
        self.path = path
        data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        self.servers = data.get("servers", {})
        self.default = data.get("default")
        self.language = data.get("language", "en")
        if self.language not in LANGUAGES:
            self.language = "en"
        self.auto = data.get("auto", False)
        self.favorites = data.get("favorites", False)
        if "host" in data:
            self.put(None, data)

    def save(self):
        data = dict(servers=self.servers, default=self.default, language=self.language,
                    auto=self.auto, favorites=self.favorites)
        atomic(self.path, json.dumps(data, ensure_ascii=False, indent=2).encode())

    def put(self, key, data):
        key = key or uuid4().hex
        profile = {k:data.get(k, "") for k in ("name","host","port","user","root","target","mode","key","pin")}
        if data.get("cloud"):
            profile["cloud"] = True
            if data.get("direct"):
                profile["direct"] = True
        profile["favorite"] = self.servers.get(key, {}).get("favorite", False)
        self.servers[key] = profile
        if not self.default:
            self.default = key
        self.save()
        return key

    def remove(self, key):
        del self.servers[key]
        if key == self.default:
            self.default = next(iter(self.servers), None)
        self.save()

    def startup(self):
        return [k for k, p in self.servers.items()
                if not p.get("cloud") and ((self.auto and k == self.default) or (self.favorites and p["favorite"]))]


def key_locked(path):
    import base64
    key = Path(path).expanduser()
    if not key.is_file():
        raise ValueError(tr("Select a private key file"))
    with key.open("rb") as f:
        lines = f.read(2048).splitlines()
    if not lines or b"PRIVATE KEY" not in lines[0]:
        raise ValueError(tr("Select the private key instead of the .pub file"))
    if b"OPENSSH" in lines[0]:
        header = base64.b64decode(b"".join(lines[1:])[:40])
        return not header.startswith(b"openssh-key-v1\x00\x00\x00\x00\x04none")
    return any(b"ENCRYPTED" in line for line in lines[:3])
