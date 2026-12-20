from language import tr
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

DATA = Path.home() / ".hermes-drive"
PROFILE = DATA / "profile.json"
RCLONE = shutil.which("rclone", path=str(Path(sys.executable).parent) + os.pathsep + os.environ.get("PATH", "")) or "rclone"
if getattr(sys, "frozen", False) and sys.platform == "darwin":
    RCLONE = str(Path(sys._MEIPASS) / "rclone")
if os.name == "nt":
    import win_drive
    if getattr(sys, "frozen", False):
        RCLONE = str(Path(sys._MEIPASS) / "rclone.exe")
if sys.platform.startswith("linux"):
    bundled = Path(__file__).resolve().with_name("rclone")
    if bundled.is_file():
        RCLONE = str(bundled)
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def linux_mount_available():
    return bool(shutil.which("fusermount3") and os.access("/dev/fuse", os.R_OK | os.W_OK))


def fuse_t_available():
    if sys.platform != "darwin":
        return True
    library = Path("/usr/local/lib/libfuse-t.dylib")
    helper = Path("/Library/Frameworks/fuse_t.framework/Resources/go-nfsv4")
    return (library.is_file() and os.access(library, os.R_OK)
            and helper.is_file() and os.access(helper, os.X_OK))


def run(args, env=None, secret=None, timeout=30):
    result = subprocess.run(args, input=secret, capture_output=True, text=True,
                            encoding="utf8", errors="replace", env=env,
                            creationflags=FLAGS, timeout=timeout)
    if result.returncode:
        raise RuntimeError(result.stderr.strip()[-800:] or tr("Connection failed"))
    return result.stdout


def scan(host, port):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.:-]*", host) or not 1 <= int(port) <= 65535:
        raise ValueError(tr("Check the host and port"))
    scanner = "ssh-keyscan"
    if os.name == "nt":
        scanner = str(Path(os.environ["SystemRoot"]) / "System32/OpenSSH/ssh-keyscan.exe")
        if not Path(scanner).is_file():
            raise RuntimeError(tr("Enable OpenSSH Client in Windows Optional Features."))
    lines = run([scanner, "-T", "6", "-p", port, "-t", "ed25519,ecdsa,rsa", host])
    keys = [s.split() for s in lines.splitlines() if s and not s.startswith("#")]
    if not keys:
        raise ValueError(tr("Server did not provide an SSH key"))
    _, kind, key = min(keys, key=lambda k: k[1] != "ssh-ed25519")
    digest = hashlib.sha256(base64.b64decode(key)).digest()
    return kind + " " + key, kind + " SHA256:" + base64.b64encode(digest).decode().rstrip("=")


class Drive:
    def __init__(self, profile, password):
        p = self.profile = profile
        host, port = p["host"], p["port"]
        address = host if int(port) == 22 else f"[{host}]:{int(port)}"
        DATA.mkdir(mode=0o700, exist_ok=True)
        known = DATA / (hashlib.sha256((address + p["pin"]).encode()).hexdigest() + ".hosts")
        known.write_text(address + " " + p["pin"] + "\n")
        settings = dict(TYPE="sftp", HOST=host, PORT=port, USER=p["user"],
                        KNOWN_HOSTS_FILE=str(known), SHELL_TYPE="none")
        kind = p["pin"].split()[0]
        settings["HOST_KEY_ALGORITHMS"] = "rsa-sha2-512 rsa-sha2-256" if kind == "ssh-rsa" else kind
        if p["mode"] == 0:
            if not password:
                raise ValueError(tr("Enter a password"))
            settings["PASS"] = run([RCLONE, "obscure", "-"], secret=password).strip()
        elif p["mode"] == 1:
            key = Path(p["key"]).expanduser().absolute()
            if not key.is_file() or key.suffix == ".pub":
                raise ValueError(tr("Select a key file"))
            settings["KEY_FILE"] = str(key)
            if password:
                settings["KEY_FILE_PASS"] = run([RCLONE, "obscure", "-"], secret=password).strip()
        else:
            settings["KEY_USE_AGENT"] = "true"
        self.env = {k:v for k,v in os.environ.items() if not k.upper().startswith("RCLONE_")}
        self.env.update({"RCLONE_CONFIG_HERMES_" + k:v for k,v in settings.items()})
        self.cmd = [RCLONE, "--config", "", "--retries", "1", "--low-level-retries", "2", "--contimeout", "10s"]
        self.root = "hermes:" + p["root"].rstrip("/")
        if p["root"] == "/":
            self.root += "/"

    def remote(self, parts):
        for name in parts:
            if name in ("", ".", "..") or any(c in name for c in "/\\\0"):
                raise ValueError(tr("Invalid filename"))
        return self.root + ("/" if parts and not self.root.endswith(("/", ":")) else "") + "/".join(parts)

    def listing(self, parts):
        return json.loads(run(self.cmd + ["lsjson", self.remote(parts)], self.env))

    def mkdir(self, parts):
        if not parts:
            raise ValueError(tr("Invalid filename"))
        run(self.cmd + ["mkdir", self.remote(parts)], self.env)

    def remove_folder(self, parts):
        if not parts:
            raise ValueError(tr("Invalid filename"))
        path = self.remote(parts)
        # Verify each descendant without following links before a recursive deletion.
        for index, name in enumerate(parts):
            parent = self.remote(parts[:index])
            rows = json.loads(run(self.cmd + ["lsjson", "--sftp-skip-links", parent], self.env))
            if not any(row["Name"] == name and row["IsDir"] for row in rows):
                raise ValueError(tr("Invalid filename"))
        run(self.cmd + ["purge", "--sftp-skip-links", path], self.env, timeout=None)

    def transfer(self, parts, local, upload):
        if upload and any(entry["Name"] == parts[-1] for entry in self.listing(parts[:-1])):
            raise FileExistsError(tr("A file or folder with this name already exists on the server"))
        if not upload and os.path.lexists(local):
            raise FileExistsError(tr("Choose a different filename"))
        pair = [str(local), self.remote(parts)]
        run(self.cmd + ["copyto", "--immutable", "--checksum", * (pair if upload else pair[::-1])],
            self.env, timeout=None)

    def mount(self, target, log):
        if sys.platform.startswith("linux") and not linux_mount_available():
            raise RuntimeError(tr("Install FUSE 3 and check access to /dev/fuse."))
        if os.name == "nt":
            if not re.fullmatch("[A-Za-z]:", target) or os.path.exists(target + "\\"):
                raise ValueError(tr("Choose an available drive letter such as H:"))
        else:
            path = Path(target)
            if not path.is_absolute():
                raise ValueError(tr("Enter an absolute path"))
            path.mkdir(parents=True, exist_ok=True)
            if path.is_symlink() or path.is_mount() or any(path.iterdir()):
                raise ValueError(tr("Choose an empty local folder"))
        identity = json.dumps([self.profile[k] for k in ("host", "port", "user", "root", "pin")] + [target])
        cache = DATA / "cache" / hashlib.sha256(identity.encode()).hexdigest()
        cmd = self.cmd + ["mount", self.root, target, "--vfs-cache-mode", "writes",
                          "--cache-dir", str(cache), "--vfs-write-back", "0s", "--dir-cache-time", "5s"]
        if os.name == "nt":
            return win_drive.mount(cmd, self.env, log)
        if sys.platform == "darwin":
            cmd.extend(["--volname", Path(target).name])
        return subprocess.Popen(cmd, env=self.env, stderr=log, creationflags=FLAGS)


def unmount(process, target):
    if sys.platform == "darwin" and os.path.ismount(target):
        run(["/usr/sbin/diskutil", "unmount", target])
    elif os.name == "posix" and os.path.ismount(target):
        run([shutil.which("fusermount3") or "fusermount", "-u", target])
    elif os.name == "nt" and process.poll() is None:
        win_drive.unmount(process)
    elif process.poll() is None:
        process.terminate()
    process.wait(timeout=12)
