import json
from pathlib import Path
import plistlib
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import profiles


class Settings(unittest.TestCase):
    def test_upgrade(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "profile.json"
            old = dict(host="host", user="user", port="22", pin="pin", root="/", key="~/.ssh/test",
                       password="never-store", mode=1, target="/one")
            path.write_text(json.dumps(old))
            store = profiles.Profiles(path)
            a = store.default
            self.assertEqual(store.servers[a]["pin"], "pin")
            self.assertNotIn("never-store", path.read_text())
            b = store.put(None, dict(old, host="other", target="/two"))
            store.default = b
            store.language = "en"
            self.assertFalse(store.startup())
            store.auto = True
            self.assertEqual(store.startup(), [b])
            store.favorites = True
            for item in store.servers.values():
                item["favorite"] = True
            store.save()
            loaded = profiles.Profiles(path)
            self.assertEqual(loaded.startup(), [a, b])
            self.assertEqual(loaded.language, "en")
            loaded.remove(b)
            self.assertEqual(loaded.default, a)

    def test_login_toggle(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "login.plist"
            with patch.object(profiles, "AGENT", path), patch.object(profiles, "LINUX", False):
                profiles.login_item(True)
                self.assertTrue(plistlib.loads(path.read_bytes())["RunAtLoad"])
                profiles.login_item(False)
                self.assertFalse(path.exists())

    def test_server_actions(self):
        from main import QApplication, Window
        app = QApplication.instance() or QApplication([])
        with TemporaryDirectory() as temp, patch("main.Window.setup_tray"):
            path = Path(temp) / "profile.json"
            store = profiles.Profiles(path)
            for name in ("alpha", "beta"):
                store.put(None, dict(host=name, user="test", root="/", target="/"+name, mode=2))
            with patch("main.PROFILE", path):
                w = Window()
                w.show()
                app.processEvents()
                item = w.servers.topLevelItem(1)
                w.servers.setCurrentItem(item)
                w.favorite_changed(item, 2)
                w.set_default()
                self.assertTrue(w.store.servers[w.store.default]["favorite"])
                w.store.favorites = True
                with patch("servers.linux_mount_available", return_value=True), patch("servers.fuse_t_available", return_value=True), patch.object(w, "start_disk") as start:
                    w.enqueue(w.store.startup())
                    start.assert_called_once()
                w.close()
