from email.message import Message
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from cloud import Cloud

ORIGIN = "https://demo.agents.nousresearch.com/"


def reply(data, file=False):
    response = BytesIO(data)
    response.headers = Message()
    response.headers["Content-Disposition" if file else "Content-Type"] = "attachment" if file else "application/json"
    return response


class TestCloud(unittest.TestCase):
    @patch("cloud.sign_in", return_value="test")
    def test_session(self, auth):
        c = Cloud(ORIGIN)
        c.opener = Mock()
        c.opener.open.side_effect = [
            reply(b'{"path":"/workspace","entries":[{"name":"demo","is_directory":true},{"name":"../escape"}]}'),
            reply(b'{"entries":[]}'), reply(b"abc", True), reply(b"abc", True), reply(b'{}')]
        self.assertEqual([row["Name"] for row in c.connect()], ["demo"])
        auth.assert_called_once_with(ORIGIN)
        with self.assertRaises(ValueError):
            c.listing([".."])
        self.assertEqual(c.listing(["demo"]), [])
        with TemporaryDirectory() as tmp:
            dest = Path(tmp) / "file"
            c.transfer(["file"], dest, False)
            self.assertEqual(dest.read_bytes(), b"abc")
            with self.assertRaises(FileExistsError):
                c.transfer(["file"], dest, False)
            c.transfer(["file"], dest, True)
        requests = [call.args[0] for call in c.opener.open.call_args_list]
        for req in requests:
            self.assertTrue(req.full_url.startswith(ORIGIN + "api/files"))
            self.assertEqual(req.get_header("Authorization"), "Bearer test")
        self.assertIn(b'name="overwrite"\r\n\r\nfalse', requests[-1].data)
        self.assertIn(b"\r\nabc\r\n", requests[-1].data)
        c.close()
        with self.assertRaises(RuntimeError):
            c.listing([])

    @patch("cloud.sign_in", return_value="test")
    def test_denied(self, auth):
        c = Cloud(ORIGIN)
        c.opener = Mock()
        c.opener.open.side_effect = RuntimeError("403")
        with self.assertRaisesRegex(RuntimeError, "403"):
            c.connect()
        self.assertIsNone(c.token)
