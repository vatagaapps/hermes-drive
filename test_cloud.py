import unittest
from unittest.mock import Mock
from pathlib import Path
from tempfile import TemporaryDirectory

from cloud import Cloud


class TestCloud(unittest.TestCase):
    def test_session(self):
        c = Cloud.__new__(Cloud)
        c.receive = Mock(return_value=dict(agent="https://example.org/", path="/workspace",
            entries=[dict(name="📁", is_directory=True), dict(name="../escape")]))
        self.assertEqual([row["Name"] for row in c.connect()], ["📁"])
        with self.assertRaises(ValueError):
            c.listing([".."])
        c.request = Mock(return_value=dict(data="AAEC", ok=True))
        with TemporaryDirectory() as tmp:
            dest = Path(tmp) / "file"
            c.transfer(["file"], dest, False)
            self.assertEqual(dest.read_bytes(), bytes(range(3)))
            with self.assertRaises(FileExistsError):
                c.transfer(["file"], dest, False)
            c.transfer(["file"], dest, True)
            c.request.assert_called_with("upload", ["file"], "AAEC")

    def test_denied(self):
        c = Cloud.__new__(Cloud)
        c.process = Mock()
        c.process.stdout.readline.return_value = b'{"error":403}'
        with self.assertRaisesRegex(RuntimeError, "403"):
            c.connect()
        c.process.wait.assert_called_once()
