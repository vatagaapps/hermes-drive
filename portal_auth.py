"""Nous Portal OAuth for public desktop clients. Portal management tokens are kept in memory only."""
import base64
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import secrets
import subprocess
import sys
import os
import time
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from language import tr

PORTAL = "https://portal.nousresearch.com"
RESOURCE = PORTAL + "/mcp"
SCOPE = "mcp:manage_agents"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def post(path, fields, form=False, headers=None):
    body = urlencode(fields) if form else json.dumps(fields)
    content = "application/x-www-form-urlencoded" if form else "application/json"
    req = Request(PORTAL + path, body.encode(), {"Content-Type": content, **(headers or {})})
    return build_opener(NoRedirect).open(req, timeout=20)


class Callback(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        url = urlsplit(self.path)
        query = parse_qs(url.query)
        if (self.headers.get("Host") != self.server.address or url.path != "/callback"
                or query.get("state") != [self.server.state]):
            self.send_error(400)
            return
        codes = query.get("code", [])
        self.server.code = codes[0] if len(codes) == 1 and "error" not in query else None
        self.send_response(200)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(b"Hermes Drive - You can close this tab.")


class Listener(HTTPServer):
    allow_reuse_address = False

    def get_request(self):
        sock, addr = super().get_request()
        sock.settimeout(2)
        return sock, addr


def sign_in(origin=None, *, session=False):
    if origin is not None and (not origin or agent_origin(origin) != origin):
        raise ValueError(tr("Operation failed"))
    with Listener(("127.0.0.1", 0), Callback) as server:
        server.address = "127.0.0.1:" + str(server.server_port)
        redirect = "http://" + server.address + "/callback"
        server.state = secrets.token_urlsafe(32)
        verifier = secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        params = dict(redirect_uri=redirect, state=server.state, code_challenge=challenge,
                      code_challenge_method="S256")
        if origin:
            endpoint = origin + "auth/native/authorize"
        else:
            registration = dict(client_name="Hermes Drive", redirect_uris=[redirect],
                                grant_types=["authorization_code"], response_types=["code"],
                                token_endpoint_auth_method="none", scope=SCOPE)
            with post("/api/oauth/register", registration) as response:
                client = json.load(response)["client_id"]
            common = dict(client_id=client, redirect_uri=redirect, resource=RESOURCE)
            params.update(common, response_type="code", scope=SCOPE)
            endpoint = PORTAL + "/oauth/authorize"
        url = endpoint + "?" + urlencode(params)
        if os.name == "nt":
            os.startfile(url)
        else:
            launcher = "xdg-open" if sys.platform.startswith("linux") else "/usr/bin/open"
            subprocess.run([launcher, url], check=True)
        server.timeout = 0.5
        deadline = time.monotonic() + 180
        while not hasattr(server, "code") and time.monotonic() < deadline:
            server.handle_request()
        if not getattr(server, "code", None):
            raise RuntimeError(tr("Connection canceled"))
    fields = dict(code=server.code, code_verifier=verifier)
    if origin:
        req = Request(origin + "auth/native/token", json.dumps(fields).encode(),
                      {"Content-Type": "application/json"})
        response = build_opener(NoRedirect).open(req, timeout=20)
    else:
        fields.update(common, grant_type="authorization_code")
        response = post("/api/oauth/token", fields, form=True)
    with response:
        result = json.load(response)
        token = result["access_token"]
    if not token:
        raise RuntimeError(tr("Connection canceled"))
    return result if origin and session else token


def list_agents(token):
    headers = {"Authorization": "Bearer " + token, "Accept": "application/json, text/event-stream"}

    def rpc(method, params, number=None):
        body = dict(jsonrpc="2.0", method=method, params=params)
        if number is not None:
            body["id"] = number
        with post("/mcp", body, headers=headers) as response:
            if response.headers.get("Mcp-Session-Id"):
                headers["Mcp-Session-Id"] = response.headers["Mcp-Session-Id"]
            if number is None:
                return
            if response.headers.get_content_type() == "text/event-stream":
                for line in response:
                    if line.startswith(b"data:") and line[5:].strip():
                        msg = json.loads(line[5:])
                        if msg.get("id") == number:
                            break
                else:
                    raise RuntimeError(tr("Operation failed"))
            else:
                msg = json.load(response)
            if "error" in msg or msg["result"].get("isError"):
                raise RuntimeError(tr("Operation failed"))
            return msg["result"]

    info = rpc("initialize", dict(protocolVersion="2025-06-18", capabilities={},
                                  clientInfo=dict(name="Hermes Drive", version="0.6.0")), 1)
    headers["MCP-Protocol-Version"] = info["protocolVersion"]
    rpc("notifications/initialized", {})
    tools = rpc("tools/list", {}, 2)["tools"]
    schema = next(t["inputSchema"] for t in tools if t["name"] == "agents")
    props = schema.get("properties", {})
    args = {"action": "list"} if "action" in props else {}
    result = rpc("tools/call", dict(name="agents", arguments=args), 3)
    data = result.get("structuredContent")
    if data is None:
        data = json.loads(result["content"][0]["text"])
    rows = data if isinstance(data, list) else data["agents"]
    return [(str(row["name"]), dashboard_url(row)) for row in rows]


def dashboard_url(row):
    # Agent metadata may come from a shared workspace. Never open an arbitrary
    # URL or pass the management token to the dashboard.
    for key in ("dashboard_url", "dashboardUrl", "url", "hostname", "host", "domain"):
        value = row.get(key)
        if not isinstance(value, str) or any(c.isspace() or ord(c) < 32 for c in value):
            continue
        try:
            url = urlsplit(value if "://" in value else "https://" + value)
        except ValueError:
            continue
        host = url.hostname or ""
        if (url.scheme == "https" and url.netloc == host and host.isascii()
                and host.endswith(".nousresearch.com") and not url.query and not url.fragment
                and all(part.replace("-", "").isalnum() for part in host.split("."))):
            return "https://" + host + (url.path or "/")
    return PORTAL + "/"

def agent_origin(value):
    import re
    url = dashboard_url({"dashboard_url": value})
    host = urlsplit(url).hostname
    if re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}\.agents\.nousresearch\.com", host):
        return "https://" + host + "/"
    return ""
