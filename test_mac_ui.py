import sys
import unittest
from unittest.mock import patch
from pathlib import Path


@unittest.skipUnless(sys.platform == "darwin", "macOS")
class MacUi(unittest.TestCase):
    def test_controls(self):
        from main import QApplication, Window
        from PySide6.QtTest import QTest
        from PySide6.QtCore import Qt
        app = QApplication.instance() or QApplication([])
        with patch("main.PROFILE", Path("build/nonexistent-profile")), patch.object(Window, "setup_tray"), patch.object(Window, "connect_drive") as login:
            w = Window()
            w.tray = None
            w.show()
            app.processEvents()
            self.assertEqual(w.pages.currentIndex(), 2)
            w.edit_new()
            w.mode.setCurrentIndex(1)
            self.assertTrue(w.fields["key"].isVisible())
            self.assertFalse(w.password.isVisible())
            w.mode.setCurrentIndex(2)
            self.assertFalse(w.fields["key"].isVisible())
            w.mode.setCurrentIndex(0)
            QTest.keyClick(w.password, Qt.Key_Return)
            login.assert_called_once()
            w.saved = dict(host="demo", root="/")
            w.pages.setCurrentIndex(1)
            w.activateWindow()
            app.processEvents()
            w.display([], [dict(Name="file", IsDir=False, Size=3, ModTime="")])
            self.assertFalse(w.up.isEnabled())
            w.tree.setCurrentItem(w.tree.topLevelItem(0))
            self.assertTrue(w.download_btn.isEnabled())
            with patch.object(w,"refresh") as refresh:
                QTest.keyClick(w.tree, Qt.Key_R, Qt.ControlModifier)
                refresh.assert_called_once()
            w.disconnect_drive()
            w.close()

    def test_dock_lifecycle(self):
        import mac_dock
        from main import QApplication, Window
        from PySide6.QtTest import QTest
        app = QApplication.instance() or QApplication([])
        if app.platformName() != "cocoa":
            self.skipTest("Requires a macOS desktop")
        old = app.quitOnLastWindowClosed()
        with patch("main.PROFILE", Path("build/nonexistent-profile")):
            w = Window()
            try:
                w.show_window()
                QTest.qWait(300)
                self.assertTrue(w.tray.isVisible())
                self.assertFalse(app.quitOnLastWindowClosed())
                self.assertEqual(mac_dock.policy(), mac_dock.REGULAR)
                for _ in range(2):
                    w.close()
                    QTest.qWait(350)
                    self.assertFalse(w.isVisible())
                    self.assertTrue(w.tray.isVisible())
                    self.assertEqual(mac_dock.policy(), mac_dock.ACCESSORY)
                    w.show_action.trigger()
                    QTest.qWait(350)
                    self.assertTrue(w.isVisible())
                    self.assertEqual(mac_dock.policy(), mac_dock.REGULAR)
            finally:
                mac_dock.set_visible(True)
                w.tray.hide()
                w.close()
                app.setQuitOnLastWindowClosed(old)


@unittest.skipUnless(sys.platform == "darwin", "macOS")
class CloudWindow(unittest.TestCase):
    def test_add_reopen_and_delete(self):
        from tempfile import TemporaryDirectory
        from main import QApplication, Window
        from PySide6.QtWidgets import QMessageBox, QInputDialog
        from profiles import Profiles
        app = QApplication.instance() or QApplication([])
        with TemporaryDirectory() as tmp, patch("main.PROFILE", Path(tmp)/"profile"), patch.object(Window, "setup_tray"), patch("cloud.Cloud") as cls:
            w = Window()
            w.show()
            app.processEvents()
            with patch.object(QInputDialog, "getItem", return_value=("Hermes Cloud", True)), patch.object(w, "portal_login") as login:
                w.choose_protocol()
                login.assert_called_once()
            drive = cls.return_value
            drive.root = "/workspace"
            drive.storage_error = None
            drive.connect.return_value = [dict(Name="file", IsDir=False, Size=1, ModTime="")]
            drive.remote.return_value = "/workspace/file"
            w.job = lambda title, work, done, *args: done(work())
            origin = "https://demo.agents.nousresearch.com/"
            w.open_cloud(origin, "Demo Server")
            self.assertEqual(w.home.text(), "Demo Server")
            self.assertTrue(w.connection.isHidden())
            self.assertNotIn("https", w.location.text())
            w.show_servers()
            w.store = Profiles(Path(tmp)/"profile")
            w.reload_servers()
            self.assertFalse(w.volume_btn.isEnabled())
            w.visit()
            cls.assert_called_with(origin, restore=True)
            self.assertEqual(len(w.store.servers), 1)
            w.tree.setCurrentItem(w.tree.topLevelItem(0))
            self.assertTrue(w.delete_file_btn.isEnabled())
            with patch.object(QMessageBox, "exec", lambda box: box.button(QMessageBox.Cancel).click()):
                w.delete_file()
                drive.delete.assert_not_called()
            with patch.object(QMessageBox, "exec", lambda box: next(b for b in box.buttons() if box.buttonRole(b) == QMessageBox.DestructiveRole).click()):
                w.delete_file()
                drive.delete.assert_called_once_with(["file"])
            w.close()
