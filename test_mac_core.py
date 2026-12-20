from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import language
from mac_core import Core


class MacCore(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(setattr, language, "language", language.language)
        self.path = Path(tmp.name) / "profile.json"
        self.core = Core(self.path)

    @patch("mac_core.Cloud")
    def test_cloud_profile_and_operations(self, cloud):
        agent = "https://demo.agents.nousresearch.com/"
        profile = dict(name="Example", host=agent, cloud=True)
        session = cloud.return_value
        session.root = "/workspace"
        session.storage_error = None
        session.connect.return_value = []
        self.core.handle(dict(op="connect", profile=profile))
        key = self.core.current
        self.assertEqual(self.core.state()["servers"][0]["name"], "Example")
        other = Core(self.path)
        other.handle(dict(op="connect", id=key))
        cloud.assert_called_with(agent, restore=True)
        other.handle(dict(op="mkdir", parts=[], name="test"))
        session.mkdir.assert_called_once_with(["test"])
        with self.assertRaises(ValueError):
            other.handle(dict(op="mkdir", parts=[], name="../bad"))
        other.handle(dict(op="delete", parts=["test"], entries=[dict(name="file")]))
        session.delete.assert_called_once_with(["test","file"])
        other.handle(dict(op="favorite", id=key))
        self.assertTrue(Core(self.path).store.servers[key]["favorite"])

    @patch("mac_core.Drive")
    @patch("mac_core.scan", return_value=("pin","fingerprint"))
    def test_ssh_trust(self, scan, drive):
        p = dict(name="Example", host="example.org", user="test", root=".", target="/tmp/demo",
                 port="22", mode=0)
        args = dict(op="connect", profile=p)
        self.assertIn("prompt", self.core.handle(args))
        args["password"] = "test-secret"
        self.assertEqual(self.core.handle(args)["trust"], "pin")
        drive.assert_not_called()
        self.assertFalse(self.path.exists())
        args["trust"] = "pin"
        self.core.handle(args)
        self.assertNotIn("test-secret", self.path.read_text())
        args["id"] = self.core.current
        scan.return_value = ("changed","fingerprint")
        with self.assertRaises(ValueError):
            self.core.handle(args)

    def test_file_timestamps(self):
        from mac_core import file_rows
        rows = file_rows([{"ModTime": value} for value in (
            "2026-12-01T10:00:00.123456789Z", "2026-12-01T12:00:00.123456+02:00",
            "2026-12-01T10:00:00.5", "", "invalid")])
        self.assertEqual(rows[0]["ModifiedAt"], rows[1]["ModifiedAt"])
        self.assertIn("ModifiedAt", rows[2])
        self.assertNotIn("ModifiedAt", rows[3])
        self.assertNotIn("ModifiedAt", rows[4])
