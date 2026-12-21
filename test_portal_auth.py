import base64
import hashlib
from io import BytesIO
import json
import threading
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from urllib.request import build_opener, ProxyHandler
from urllib.error import HTTPError

import portal_auth


class BrowserLogin(unittest.TestCase):
    @patch("portal_auth.sys.platform", "linux")
    def test_callback(self):
        for denied, origin in [(False, None), (True, None), (False, "https://demo.agents.nousresearch.com/")]:
            params = {}
            results = []

            def browser(cmd, check):
                self.assertEqual(cmd[0], "xdg-open")
                if origin:
                    self.assertTrue(cmd[1].startswith(origin + "auth/native/authorize?"))
                params.update(parse_qs(urlsplit(cmd[1]).query))
                def callback():
                    opener = build_opener(ProxyHandler({}))
                    url = params["redirect_uri"][0] + "?state="
                    try:
                        opener.open(url + "invalid&code=test", timeout=3)
                    except HTTPError as err:
                        results.append(err.code)
                    end = "&error=access_denied" if denied else "&code=valid"
                    with opener.open(url + params["state"][0] + end, timeout=3) as reply:
                        results.append(reply.status)
                self.worker = threading.Thread(target=callback)
                self.worker.start()

            def post(path, fields, form=False):
                if path.endswith("register"):
                    return BytesIO(b'{"client_id":"dummy"}')
                self.assertEqual(fields["code"], "valid")
                digest = hashlib.sha256(fields["code_verifier"].encode()).digest()
                self.assertEqual(base64.urlsafe_b64encode(digest).decode().rstrip("="), params["code_challenge"][0])
                return BytesIO(json.dumps({"access_token":"test"}).encode())

            def exchange(req, timeout):
                self.assertEqual(req.full_url, origin + "auth/native/token")
                return post(req.full_url, json.loads(req.data))

            with patch("portal_auth.build_opener") as opener, patch("portal_auth.post", post), patch("portal_auth.subprocess.run", browser):
                opener.return_value.open.side_effect = exchange
                if denied:
                    with self.assertRaises(RuntimeError):
                        portal_auth.sign_in(origin)
                else:
                    self.assertEqual(portal_auth.sign_in(origin), "test")
                self.worker.join()
                self.assertEqual(results, [400, 200])

    def test_dashboard_links(self):
        url = "https://demo.nousresearch.com/dashboard"
        self.assertEqual(portal_auth.dashboard_url({"dashboard_url": url}), url)
        for invalid in (None, "https://demo.nousresearch.com.example.org", "http://demo.nousresearch.com",
                        "https://foo@demo.nousresearch.com", url + "?token=secret", "file:///tmp"):
            self.assertEqual(portal_auth.dashboard_url({"dashboardUrl": invalid}), portal_auth.PORTAL + "/")

    def test_agent_origin(self):
        host = "demo-123.agents.nousresearch.com"
        expected = "https://" + host + "/"
        self.assertEqual(portal_auth.agent_origin(host), expected)
        self.assertEqual(portal_auth.agent_origin(expected + "dashboard"), expected)
        for invalid in ("", host + ".example.com", "http://" + host, "portal.nousresearch.com", "https://user@" + host):
            self.assertFalse(portal_auth.agent_origin(invalid))
