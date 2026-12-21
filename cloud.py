"""Direct HTTPS access to one Hermes agent, authenticated in the default browser."""
from datetime import datetime
import json
import posixpath
import secrets
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPCookieProcessor
from urllib.request import Request, build_opener

from language import tr
from portal_auth import NoRedirect, agent_origin, sign_in

LIMIT = 16 * 1024 * 1024


class Cloud:
    def __init__(self, origin, *, restore=False):
        if not origin or origin != agent_origin(origin):
            raise ValueError(tr("Operation failed"))
        self._initialize(origin, restore)

    def _initialize(self, origin, restore=False):
        self.restore = restore
        self.credentials = {}
        self.storage_error = None
        self.agent = origin
        self.opener = build_opener(NoRedirect)
        self.token = None

    def close(self):
        self.credentials = {}
        self.token = None

    def store_session(self, value=None):
        from session_store import session
        return session(self.agent, value)

    def remember(self, result):
        self.token = result["access_token"]
        self.credentials = {k: result[k] for k in ("access_token", "refresh_token", "provider") if result.get(k)}
        try:
            self.store_session(self.credentials)
        except OSError as exc:
            self.storage_error = exc

    def renew(self):
        refresh = self.credentials.get("refresh_token")
        if refresh:
            fields = dict(refresh_token=refresh, provider=self.credentials.get("provider", ""))
            req = Request(self.agent + "auth/native/refresh", json.dumps(fields).encode(),
                          {"Content-Type": "application/json"})
            try:
                with self.opener.open(req, timeout=20) as response:
                    result = json.load(response)
                if not result.get("refresh_token"):
                    result["refresh_token"] = refresh
                self.remember(result)
                return True
            except HTTPError as exc:
                if exc.code != 401:
                    raise
        self.remember(sign_in(self.agent, session=True))
        return False

    def connect(self):
        if self.restore:
            try:
                self.credentials = self.store_session() or {}
            except (OSError, ValueError) as exc:
                self.storage_error = exc
                self.credentials = {}
            self.token = self.credentials.get("access_token")
        if not self.token:
            self.renew()
        try:
            reply = self.request()
            self.root = reply["path"]
            return self.rows(reply)
        except Exception:
            self.close()
            raise

    def mkdir(self, parts):
        if not parts:
            raise ValueError(tr("Invalid filename"))
        self.request(self.remote(parts), mkdir=True)

    def remove_folder(self, parts):
        if not parts:
            raise ValueError(tr("Invalid filename"))
        if self.request(self.remote(parts), delete=True, recursive=True).get("ok") is not True:
            raise RuntimeError(tr("Operation failed"))

    def delete(self, parts):
        if not parts:
            raise ValueError(tr("Operation failed"))
        reply = self.request(self.remote(parts), delete=True)
        if reply.get("ok") is not True:
            raise RuntimeError(tr("Operation failed"))

    def authorize(self, headers):
        if not self.token:
            raise RuntimeError(tr("Connection canceled"))
        headers["Authorization"] = "Bearer " + self.token

    def request(self, path=None, upload=None, download=False, delete=False, mkdir=False, recursive=False):
        url = self.agent + "api/files"
        headers = {}
        body = None
        if mkdir:
            url += "/mkdir"
            headers["Content-Type"] = "application/json"
            body = json.dumps(dict(path=path)).encode()
        elif delete:
            headers["Content-Type"] = "application/json"
            body = json.dumps(dict(path=path, recursive=recursive)).encode()
        elif upload is not None:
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

        def send():
            self.authorize(headers)
            return self.opener.open(Request(url, body, headers, method="DELETE" if delete else None), timeout=60)

        try:
            response = send()
        except HTTPError as exc:
            if exc.code != 401 or not self.token:
                raise
            refreshed = self.renew()
            # Never repeat a write across an interactive change of account.
            if not refreshed and (delete or mkdir or upload is not None):
                raise RuntimeError(tr("Operation failed")) from exc
            response = send()
        with response:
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


def dashboard_origin(value):
    url = urlsplit(value.strip())
    if (url.scheme not in ("http", "https") or not url.hostname or url.username is not None
            or url.path not in ("", "/") or url.query or url.fragment or url.port == 0
            or any(c.isspace() or c in "\\%" for c in url.netloc)):
        raise ValueError(tr("Check the host and port"))
    return f"{url.scheme}://{url.netloc.lower()}/"


class Dashboard(Cloud):
    """Password login with a cookie jar isolated to this connection."""

    def __init__(self, origin, user, password):
        self._initialize(dashboard_origin(origin))
        self.user = user
        self.password = password
        self.cookies = HTTPCookieProcessor()
        self.opener = build_opener(NoRedirect, self.cookies)

    def close(self):
        self.password = None
        self.cookies.cookiejar.clear()
        super().close()

    def authorize(self, headers):
        headers["Origin"] = self.agent.rstrip("/")

    def connect(self):
        try:
            with self.opener.open(self.agent + "api/auth/providers", timeout=20) as response:
                providers = [p["name"] for p in json.load(response)["providers"] if p.get("supports_password")]
            if len(providers) != 1:
                raise ValueError("Expected one password provider on " + self.agent)
            payload = dict(provider=providers[0], username=self.user, password=self.password)
            headers = {"Content-Type": "application/json"}
            self.authorize(headers)
            req = Request(self.agent + "auth/password-login", json.dumps(payload).encode(), headers)
            with self.opener.open(req, timeout=20) as response:
                if json.load(response).get("ok") is not True or not len(self.cookies.cookiejar):
                    raise RuntimeError(tr("Operation failed"))
            reply = self.request()
            self.root = reply["path"]
            return self.rows(reply)
        except Exception:
            self.close()
            raise
        finally:
            self.password = None
