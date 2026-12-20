import os
import tempfile
import time
import subprocess
from pathlib import Path
import unittest
import drive
from profiles import key_locked


class Integration(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old = drive.DATA
            self.addCleanup(setattr, drive, "DATA", old)
            drive.DATA = root / "data"
            server = root / "server"
            server.mkdir()
            (server / "Документы").mkdir()
            authorized = root / "authorized_keys"
            with authorized.open("wb") as keys:
                for name, secret in [("id_demo", ""), ("protected", "test-only")]:
                    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", secret,
                                    "-f", str(root / name)], check=True)
                    keys.write((root / (name + ".pub")).read_bytes())
            proc = subprocess.Popen([drive.RCLONE, "serve", "sftp", str(server),
                "--addr", "127.0.0.1:23481", "--user", "demo", "--pass", "demo",
                "--authorized-keys", str(authorized), "--config", "", "--cache-dir", tmp])
            try:
                time.sleep(1)
                self.assertIsNone(proc.poll())
                pin, _ = drive.scan("127.0.0.1", "23481")
                d = drive.Drive(dict(host="127.0.0.1", port="23481", user="demo",
                                    pin=pin, root="/", mode=0), "demo")
                self.assertEqual(d.listing([])[0]["Name"], "Документы")
                for name, secret in [("id_demo", ""), ("protected", "test-only")]:
                    self.assertEqual(key_locked(root / name), bool(secret))
                    keyed = drive.Drive(dict(d.profile, mode=1, key=str(root / name)), secret)
                    self.assertEqual(keyed.listing([])[0]["Name"], "Документы")
                created = ["Документы", "New folder"]
                d.mkdir(created)
                nested = server.joinpath(*created)
                self.assertTrue(nested.is_dir())
                (nested / "file").write_text("temporary")
                with self.assertRaises(ValueError):
                    d.remove_folder([])
                d.remove_folder(created)
                self.assertFalse(nested.exists())
                self.assertTrue((server / "Документы").is_dir())
                src = root / "in.txt"
                src.write_text("Привет", encoding="utf-8")
                parts = ["Документы", "test file.txt"]
                d.transfer(parts, src, True)
                with self.assertRaises(FileExistsError):
                    d.transfer(parts, src, True)
                d.transfer(parts, root / "out", False)
                if os.getenv("TEST_MOUNT"):
                    target = root / "Hermes Drive"
                    if os.name == "nt":
                        from win_drive import free_letter
                        target = Path(free_letter([]) + os.sep)
                    mountpoint = target.drive if os.name == "nt" else str(target)
                    ready = target.is_dir if os.name == "nt" else target.is_mount
                    with tempfile.TemporaryFile() as log:
                        mount = d.mount(mountpoint, log)
                        try:
                            for _ in range(100):
                                if ready() or mount.poll() is not None:
                                    break
                                time.sleep(.1)
                            if not ready():
                                log.seek(0)
                                self.fail(log.read().decode())
                            if os.sys.platform == "darwin":
                                from PySide6.QtCore import QStorageInfo
                                volume = QStorageInfo(str(target))
                                print("Finder volume:", volume.displayName(), volume.rootPath())
                                if Path("volumes.swift").exists() and os.getenv("TEST_FINDER"):
                                    subprocess.run(["swiftc", "volumes.swift", "-o", str(root / "volumes")], check=True)
                                    self.assertIn(str(target), subprocess.check_output([str(root / "volumes")], text=True))
                                print(next(line for line in subprocess.check_output(["/sbin/mount"], text=True).splitlines() if str(target) in line))
                                self.assertEqual(volume.displayName(), "Hermes Drive")
                            self.assertEqual(target.joinpath(*parts).read_bytes(), src.read_bytes())
                        finally:
                            if mount.poll() is None:
                                drive.unmount(mount, mountpoint)
                            mount.wait(10)
                            self.assertFalse(ready())
                    if os.sys.platform == "darwin":
                        self.check_startup(root, d.profile)
                self.assertEqual((root / "out").read_bytes(), src.read_bytes())
                with self.assertRaises(ValueError):
                    d.remote([".."])
            finally:
                proc.terminate()
                proc.wait(5)

    def check_startup(self, root, profile):
        from main import QApplication, Window
        from profiles import Profiles
        from unittest.mock import patch
        app = QApplication.instance() or QApplication([])
        path = root / "profile.json"
        store = Profiles(path)
        for name in ("First volume", "Second volume"):
            uid = store.put(None, dict(profile, name=name, target=str(root / name),
                                       mode=1, key=str(root / "id_demo")))
            store.servers[uid]["favorite"] = True
        store.auto = store.favorites = True
        store.save()
        with patch("main.PROFILE", path), patch.object(Window, "setup_tray"):
            window = Window()
            window.show()
            try:
                for _ in range(300):
                    app.processEvents()
                    if sum(d["ready"] for d in window.mounts.values()) == 2 or window.errors:
                        break
                    time.sleep(.05)
                self.assertFalse(window.errors)
                self.assertEqual(len(window.mounts), 2)
                from PySide6.QtWidgets import QDialog, QComboBox
                with patch.object(QDialog, "exec", lambda dialog: (
                        dialog.findChild(QComboBox).setCurrentIndex(1), QDialog.Accepted)[1]):
                    window.preferences()
                self.assertEqual(window.browse_btn.text(), "Подключиться")
                self.assertEqual(len(window.mounts), 2)
                for info in window.mounts.values():
                    self.assertTrue(info["ready"])
                    self.assertTrue((Path(info["target"]) / "Документы").is_dir())
            finally:
                for info in list(window.mounts.values()):
                    drive.unmount(info["process"], info["target"])
                window.poll_disks()
                window.close()
