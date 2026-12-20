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

    def test_multi_selection_and_menu(self):
        from tempfile import TemporaryDirectory
        from unittest.mock import Mock, call
        from main import QApplication, Window
        from PySide6.QtWidgets import QMessageBox, QFileDialog
        from PySide6.QtTest import QTest
        from PySide6.QtCore import Qt

        app = QApplication.instance() or QApplication([])
        with TemporaryDirectory() as tmp, patch("main.PROFILE", Path(tmp)/"profile"), patch.object(Window, "setup_tray"):
            w = Window()
            w.show()
            w.saved = dict(name="Example", root="/", cloud=True)
            w.drive = Mock()
            w.drive.remote.side_effect = lambda parts: "/".join(parts)
            w.pages.setCurrentIndex(1)
            w.sync_disk()
            w.display([], [dict(Name=name, IsDir=name=="folder", Size=1, ModTime="")
                           for name in ("folder", "a", "b", "c")])
            app.processEvents()
            tree = w.tree
            def point(i):
                return tree.visualItemRect(tree.topLevelItem(i)).center()
            QTest.mouseClick(tree.viewport(), Qt.LeftButton, Qt.NoModifier, point(1))
            QTest.mouseClick(tree.viewport(), Qt.LeftButton, Qt.ShiftModifier, point(3))
            self.assertEqual(set(w.selected_files()), {"a","b","c"})
            QTest.mouseClick(tree.viewport(), Qt.LeftButton, Qt.ControlModifier, point(2))
            self.assertEqual(set(w.selected_files()), {"a","c"})
            from PySide6.QtCore import QTimer
            seen = []
            def inspect_menu():
                menu = app.activePopupWidget()
                if menu:
                    seen.append(menu.actions())
                    menu.close()
            timer = QTimer(w)
            timer.timeout.connect(inspect_menu)
            timer.start(10)
            QTest.mouseClick(tree.viewport(), Qt.RightButton, Qt.NoModifier, point(1))
            tree.customContextMenuRequested.emit(point(1))
            self.assertIn(w.download_btn, seen[-1])
            self.assertEqual(set(w.selected_files()), {"a","c"})
            tree.customContextMenuRequested.emit(point(2))
            timer.stop()
            self.assertEqual(w.selected_files(), ["b"])
            QTest.keyClick(tree, Qt.Key_A, Qt.ControlModifier)
            self.assertEqual(set(w.selected_files()), {"a","b","c"})
            w.job = lambda title, work, done, *args: done(work())
            w.refresh = Mock()
            (Path(tmp)/"a").write_text("keep")
            with patch.object(QFileDialog, "getExistingDirectory", return_value=tmp), patch.object(QMessageBox, "exec") as warning:
                w.download()
                warning.assert_called_once()
                self.assertEqual((Path(tmp)/"a").read_text(), "keep")
                self.assertEqual(w.drive.transfer.call_count, 2)
                w.drive.transfer.assert_has_calls([call([n],str(Path(tmp)/n),False) for n in ("b","c")], any_order=True)
            with patch.object(QMessageBox, "exec", lambda box: box.button(QMessageBox.Cancel).click()):
                w.delete_file()
                w.drive.delete.assert_not_called()
            with patch.object(QMessageBox, "exec", lambda box: next(b for b in box.buttons() if box.buttonRole(b) == QMessageBox.DestructiveRole).click()):
                w.delete_file()
                self.assertEqual(w.drive.delete.call_count, 3)
                w.drive.delete.assert_has_calls([call([n]) for n in "abc"], any_order=True)
                w.refresh.assert_called_once()
            w.drive.transfer.reset_mock()
            with patch.object(QFileDialog, "getOpenFileNames", return_value=(["/tmp/x", "/tmp/y"], "")):
                w.upload()
                self.assertEqual(w.drive.transfer.call_count, 2)
                w.drive.transfer.assert_has_calls([call(["x"], "/tmp/x", True), call(["y"], "/tmp/y", True)])
            w.close()

    def test_folder_actions(self):
        from tempfile import TemporaryDirectory
        from unittest.mock import Mock
        from main import QApplication, Window
        from PySide6.QtWidgets import QMessageBox, QInputDialog
        from PySide6.QtTest import QTest
        from PySide6.QtCore import Qt
        app = QApplication.instance() or QApplication([])
        with TemporaryDirectory() as tmp, patch("main.PROFILE", Path(tmp)/"profile"), patch.object(Window, "setup_tray"):
            w = Window()
            w.show()
            w.saved = dict(name="Example", root="/", cloud=True)
            w.drive = Mock()
            w.drive.remote.side_effect = lambda parts: "/".join(parts)
            w.drive.listing.return_value = [dict(Name="New", IsDir=True, Size=0, ModTime="")]
            w.pages.setCurrentIndex(1)
            w.sync_disk()
            w.display(["parent"], [])
            w.job = lambda title, work, done, *args: done(work())
            w.activateWindow()
            app.processEvents()
            with patch.object(QInputDialog, "getText", return_value=("../other", True)):
                w.new_folder()
                w.drive.mkdir.assert_not_called()
            with patch.object(QInputDialog, "getText", return_value=("New", True)):
                QTest.keyClick(w.tree, Qt.Key_N, Qt.ControlModifier | Qt.ShiftModifier)
                w.drive.mkdir.assert_called_once_with(["parent","New"])
                w.new_folder()
                w.drive.mkdir.assert_called_once()
            self.assertEqual(w.selected_folders(), ["New"])
            self.assertTrue(w.delete_file_btn.isEnabled())
            self.assertFalse(w.download_btn.isEnabled())
            with patch.object(QMessageBox, "exec", lambda box: box.button(QMessageBox.Cancel).click()):
                w.delete_file_btn.trigger()
                w.drive.remove_folder.assert_not_called()
            with patch.object(QMessageBox, "exec", lambda box: next(b for b in box.buttons() if box.buttonRole(b) == QMessageBox.DestructiveRole).click()):
                w.delete_file_btn.trigger()
                w.drive.remove_folder.assert_called_once_with(["parent", "New"])
                w.drive.delete.assert_not_called()
            w.close()

    def test_finder_navigation_and_search(self):
        from tempfile import TemporaryDirectory
        from unittest.mock import Mock
        from main import QApplication, Window
        from mac_ui import SymbolButton
        app = QApplication.instance() or QApplication([])
        with TemporaryDirectory() as tmp, patch("main.PROFILE", Path(tmp)/"profile"), patch.object(Window, "setup_tray"):
            w = Window()
            w.saved = dict(name="Example", root="/", cloud=True)
            w.drive = Mock()
            rows = [dict(Name=n, IsDir=False, Size=2, ModTime="") for n in ("a.txt","b.pdf")]
            w.drive.listing.return_value = rows
            w.job = lambda title, work, done, *args: done(work())
            w.pages.setCurrentIndex(1)
            w.sync_disk()
            w.show()
            w.display([], rows)
            w.display(["Downloads"], rows)
            w.refresh()
            app.processEvents()
            for button in w.findChildren(SymbolButton):
                self.assertTrue(button.svg.isValid())
                self.assertTrue(button.accessibleName())
            w.previous_folder.trigger()
            self.assertEqual(w.parts, [])
            self.assertFalse(w.previous_folder.isEnabled())
            w.next_folder.trigger()
            self.assertEqual(w.folder_title.text(), "Downloads")
            w.search_action.trigger()
            w.search.setText("PDF")
            self.assertTrue(w.tree.topLevelItem(0).isHidden())
            self.assertFalse(w.tree.topLevelItem(1).isHidden())
            w.search_action.trigger()
            self.assertFalse(w.tree.topLevelItem(0).isHidden())
            w.previous_folder.trigger()
            w.display(["other"], rows)
            self.assertFalse(w.next_folder.isEnabled())
            w.show_servers()
            self.assertFalse(w.history)
            w.close()
