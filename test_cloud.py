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
    def setUp(self):
        store = patch.object(Cloud, "store_session", return_value=None)
        self.store = store.start()
        self.addCleanup(store.stop)

    @patch("cloud.sign_in", return_value={"access_token":"test"})
    def test_session(self, auth):
        c = Cloud(ORIGIN)
        c.opener = Mock()
        c.opener.open.side_effect = [
            reply(b'{"path":"/workspace","entries":[{"name":"demo","is_directory":true},{"name":"../escape"}]}'),
            reply(b'{"entries":[]}'), reply(b"abc", True), reply(b"abc", True), reply(b'{}')]
        self.assertEqual([row["Name"] for row in c.connect()], ["demo"])
        auth.assert_called_once_with(ORIGIN, session=True)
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

    @patch("cloud.sign_in", return_value={"access_token":"test"})
    def test_denied(self, auth):
        c = Cloud(ORIGIN)
        c.opener = Mock()
        c.opener.open.side_effect = RuntimeError("403")
        with self.assertRaisesRegex(RuntimeError, "403"):
            c.connect()
        self.assertIsNone(c.token)

    @patch("cloud.sign_in")
    def test_restore_refresh_delete(self, auth):
        import json
        from urllib.error import HTTPError
        self.store.return_value = {"access_token":"old","refresh_token":"reissue"}
        c = Cloud(ORIGIN, restore=True)
        c.opener = Mock()
        c.opener.open.side_effect = [
            HTTPError(ORIGIN, 401, "Expired", {}, None),
            reply(b'{"access_token":"new","refresh_token":"next"}'),
            reply(b'{"path":"/workspace","entries":[]}'),
            reply(b'{"ok":true}')]
        self.assertEqual(c.connect(), [])
        self.store.assert_called_with({"access_token":"new","refresh_token":"next"})
        auth.assert_not_called()
        with self.assertRaises(ValueError):
            c.delete([])
        c.delete(["folder", "test"])
        req = c.opener.open.call_args.args[0]
        self.assertEqual(req.get_method(), "DELETE")
        self.assertEqual(req.get_header("Authorization"), "Bearer new")
        self.assertEqual(json.loads(req.data), dict(path="/workspace/folder/test", recursive=False))

    def test_folders(self):
        import json
        c = Cloud(ORIGIN)
        c.token = "test"
        c.root = "/workspace"
        c.opener = Mock()
        c.opener.open.side_effect = [reply(b'{"ok":true}'), reply(b'{"ok":true}')]
        for parts in ([], [".."], ["a/b"]):
            with self.assertRaises(ValueError):
                c.remove_folder(parts)
        c.mkdir(["Новая папка"])
        c.remove_folder(["Новая папка"])
        create, delete = [call.args[0] for call in c.opener.open.call_args_list]
        self.assertEqual(create.full_url, ORIGIN + "api/files/mkdir")
        self.assertEqual(create.get_method(), "POST")
        self.assertEqual(json.loads(create.data), {"path":"/workspace/Новая папка"})
        self.assertEqual(delete.get_method(), "DELETE")
        self.assertEqual(json.loads(delete.data), {"path":"/workspace/Новая папка", "recursive":True})
