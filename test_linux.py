from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import profiles
import drive


class LinuxDesktop(TestCase):
    def test_login_entry(self):
        with TemporaryDirectory() as tmp, patch.object(profiles, "LINUX", True):
            path = Path(tmp) / "autostart/hermes-drive.desktop"
            with patch.object(profiles, "AGENT", path):
                profiles.login_item(True)
                self.assertIn('Exec="', path.read_text())
                self.assertIn('main.py"', path.read_text())
                profiles.login_item(False)
                self.assertFalse(path.exists())

    def test_fuse(self):
        for tool, access in [(None, True), ("fusermount3", False), ("fusermount3", True)]:
            with patch("drive.shutil.which", return_value=tool), patch("drive.os.access", return_value=access):
                self.assertEqual(drive.linux_mount_available(), bool(tool and access))

    def test_desktop(self):
        from main import Window, QApplication
        app = QApplication.instance() or QApplication([])
        with TemporaryDirectory() as tmp, patch("main.MAC", False), patch("main.LINUX", True), \
                patch("main.PROFILE", Path(tmp)/"profile.json"), patch.object(Window, "setup_tray"), \
                patch("main.linux_mount_available", return_value=False) as available:
            w = Window()
            w.show()
            app.processEvents()
            self.assertTrue(w.notice.isVisible())
            self.assertIn("FUSE 3", w.mount_hint.text())
            available.return_value = True
            self.assertTrue(w.recheck())
            w.edit_new()
            w.fields["host"].setText("example.org")
            w.store.language = "de"
            w.apply_language()
            self.assertEqual(w.fields["host"].text(), "example.org")
            self.assertEqual(w.mode.itemText(0), "Passwort")
            w.close()

    def test_source_install(self):
        import sys
        import subprocess
        import shlex
        with patch.object(sys, "path", [str(Path("linux").resolve()), *sys.path]):
            from install import install
        with TemporaryDirectory(prefix="hermes test ") as tmp, patch("install.subprocess.run") as run, \
                patch("install.rclone") as fetch, patch("install.architecture", return_value="amd64"):
            home = Path(tmp)
            install(home)
            self.assertEqual(run.call_count, 3)
            fetch.assert_called_once()
            launcher = home / ".local/bin/hermes-drive"
            self.assertEqual(shlex.split(launcher.read_text().splitlines()[1])[3],
                             str(home / ".local/lib/hermes-drive/main.py"))
            self.assertTrue((home / ".local/lib/hermes-drive/locales/ru.json").is_file())
            for module in ("cloud", "portal_auth", "session_store"):
                self.assertTrue((home / ".local/lib/hermes-drive" / (module + ".py")).is_file())
            self.assertIn(str(launcher), (home / ".local/share/applications/hermes-drive.desktop").read_text())
        subprocess.run(["sh", "-n", "linux/hermes-drive"], check=True)
