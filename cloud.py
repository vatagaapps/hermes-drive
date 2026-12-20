"""Session-only Hermes Dashboard file access through an isolated WebKit process."""
import base64
from datetime import datetime
import json
from pathlib import Path
import posixpath
import subprocess
import sys

from language import tr

LIMIT = 16 * 1024 * 1024


class Cloud:
    def __init__(self, origin=""):
        self.origin = origin
        helper = Path(getattr(sys, "_MEIPASS", Path(__file__).parent / "build")) / "Portal"
        self.process = subprocess.Popen(
            [str(helper), tr("Open your agent’s dashboard, then click here to connect"), origin],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE)

    def close(self):
        self.process.stdin.close()
        if self.process.poll() is None:
            self.process.terminate()
        self.process.wait()
        self.process.stdout.close()

    def receive(self):
        line = self.process.stdout.readline()
        if not line:
            raise RuntimeError(tr("Connection canceled"))
        reply = json.loads(line)
        if "error" in reply:
            raise RuntimeError(tr("Dashboard file access failed ({})").format(reply["error"]))
        return reply

    def connect(self):
        try:
            reply = self.receive()
            self.agent = reply["agent"]
            if getattr(self, "origin", "") and not self.agent.startswith(self.origin):
                raise RuntimeError(tr("Operation failed"))
            self.root = reply["path"]
            return self.rows(reply)
        except Exception:
            self.close()
            raise

    @staticmethod
    def valid(name):
        return isinstance(name, str) and name not in ("", ".", "..") and "/" not in name and "\0" not in name

    def request(self, op, parts, data=""):
        if not all(map(self.valid, parts)):
            raise ValueError(tr("Operation failed"))
        message = dict(expected=self.agent, op=op, path=posixpath.join(self.root, *parts), data=data)
        self.process.stdin.write((json.dumps(message) + "\n").encode())
        self.process.stdin.flush()
        return self.receive()

    def rows(self, reply):
        return [dict(Name=e["name"], IsDir=e["is_directory"], Size=e.get("size") or 0,
                     ModTime=datetime.fromtimestamp(e["mtime"]).isoformat() if e.get("mtime") else "")
                for e in reply["entries"] if self.valid(e.get("name"))]

    def listing(self, parts):
        return self.rows(self.request("list", parts))

    def transfer(self, parts, path, upload):
        if upload:
            with open(path, "rb") as source:
                data = source.read(LIMIT + 1)
            if len(data) > LIMIT:
                raise ValueError(tr("Dashboard file access failed ({})").format(413))
            if not self.request("upload", parts, base64.b64encode(data).decode()).get("ok"):
                raise RuntimeError(tr("Operation failed"))
        else:
            data = base64.b64decode(self.request("download", parts)["data"], validate=True)
            with open(path, "xb") as dest:
                dest.write(data)
