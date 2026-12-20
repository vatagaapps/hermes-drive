"""Direct HTTPS access to one Hermes agent, authenticated in the default browser."""
from datetime import datetime
import json
import posixpath
import secrets
from urllib.parse import urlencode
from urllib.request import Request, build_opener

from language import tr
from portal_auth import NoRedirect, agent_origin, sign_in

LIMIT = 16 * 1024 * 1024


class Cloud:
    def __init__(self, origin):
        if not origin or origin != agent_origin(origin):
            raise ValueError(tr("Operation failed"))
        self.agent = origin
        self.opener = build_opener(NoRedirect)
        self.token = None

    def close(self):
        self.token = None

    def connect(self):
        self.token = sign_in(self.agent)
        try:
            reply = self.request()
            self.root = reply["path"]
            return self.rows(reply)
        except Exception:
            self.close()
            raise

    def request(self, path=None, upload=None, download=False):
        if not self.token:
            raise RuntimeError(tr("Connection canceled"))
        url = self.agent + "api/files"
        headers = {"Authorization": "Bearer " + self.token}
        body = None
        if upload is not None:
            url += "/upload-stream"
            boundary = secrets.token_hex(24)
            headers["Content-Type"] = "multipart/form-data; boundary=" + boundary
            fields = []
            for name, value in (("path", path), ("overwrite", "false")):
                fields.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n')
            fields.append(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="upload"\r\n'
                          'Content-Type: application/octet-stream\r\n\r\n')
            body = "".join(fields).encode() + upload + f"\r\n--{boundary}--\r\n".encode()
        elif path is not None:
            url += ("/download?" if download else "?") + urlencode({"path": path})
        with self.opener.open(Request(url, body, headers), timeout=60) as response:
            if download:
                if response.headers.get_content_disposition() != "attachment":
                    raise RuntimeError(tr("Operation failed"))
                return self.read_file(response)
            if response.headers.get_content_type() != "application/json":
                raise RuntimeError(tr("Dashboard file access failed ({})").format(response.status))
            return json.load(response)

    @staticmethod
    def read_file(source):
        data = source.read(LIMIT + 1)
        if len(data) > LIMIT:
            raise ValueError(tr("Dashboard file access failed ({})").format(413))
        return data

    @staticmethod
    def valid(name):
        return isinstance(name, str) and name not in ("", ".", "..") and "/" not in name and "\0" not in name

    def remote(self, parts):
        if not all(map(self.valid, parts)):
            raise ValueError(tr("Operation failed"))
        return posixpath.join(self.root, *parts)

    def rows(self, reply):
        return [dict(Name=e["name"], IsDir=e["is_directory"], Size=e.get("size") or 0,
                     ModTime=datetime.fromtimestamp(e["mtime"]).isoformat() if e.get("mtime") else "")
                for e in reply["entries"] if self.valid(e.get("name"))]

    def listing(self, parts):
        return self.rows(self.request(self.remote(parts)))

    def transfer(self, parts, path, upload):
        remote = self.remote(parts)
        if upload:
            with open(path, "rb") as source:
                self.request(remote, upload=self.read_file(source))
        else:
            data = self.request(remote, download=True)
            with open(path, "xb") as dest:
                dest.write(data)
