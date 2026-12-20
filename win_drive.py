"""Windows drive integration. Only called on Windows."""
import base64
import ctypes
import http.client
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess

from language import tr


def available():
    import winreg
    for view in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WinFsp", 0,
                                winreg.KEY_READ | view) as key:
                root = Path(winreg.QueryValueEx(key, "InstallDir")[0])
            if (root / "bin/winfsp-x64.dll").is_file():
                return True
        except OSError:
            continue
    return False


def free_letter(profiles):
    used = {p["target"].upper() for p in profiles}
    mask = ctypes.windll.kernel32.GetLogicalDrives()
    for letter in "HIJKLMNOPQRSTUVWXYZDEFG":
        if not mask & (1 << (ord(letter) - 65)) and letter + ":" not in used:
            return letter + ":"
    return ""


def mount(cmd, env, log):
    if not available():
        raise RuntimeError(tr("Install WinFsp to mount a drive."))
    # Windows terminate() is abrupt. Give each mount a private loopback
    # endpoint so it can reject unmount while writes are pending.
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    password = secrets.token_urlsafe(32)
    args = cmd + ["--volname", "Hermes Drive", "--rc", "--rc-addr", f"127.0.0.1:{port}"]
    proc = subprocess.Popen(args, env=dict(env, RCLONE_RC_USER="hermes", RCLONE_RC_PASS=password),
                            stderr=log, creationflags=subprocess.CREATE_NO_WINDOW)
    proc.control = (port, password)
    return proc


def unmount(proc):
    port, password = proc.control
    auth = base64.b64encode(("hermes:" + password).encode()).decode()

    def post(method):
        client = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            client.request("POST", "/" + method, b"{}", {"Authorization": "Basic " + auth,
                                                         "Content-Type": "application/json"})
            res = client.getresponse()
            if res.status != 200:
                raise RuntimeError(f"rclone {method}: HTTP {res.status}")
            return json.loads(res.read() or b"{}")
        finally:
            client.close()

    cache = post("vfs/stats")["diskCache"]
    if any(cache.get(k) for k in ("uploadsInProgress", "uploadsQueued", "erroredFiles")):
        raise RuntimeError(tr("Finish operations and unmount all drives before quitting"))
    post("core/quit")
