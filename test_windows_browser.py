from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

import main
from PySide6.QtCore import Qt


class BrowserTest(TestCase):
    def test_files(self):
        app = main.QApplication.instance() or main.QApplication([])
        with TemporaryDirectory() as tmp, mock.patch.object(main, "MAC", False), \
                mock.patch.object(main, "PROFILE", Path(tmp) / "test.json"), \
                mock.patch.object(main.Window, "setup_tray"):
            w = main.Window()
            w.saved = dict(cloud=True, name="Demo", root="/")
            w.drive = mock.Mock()
            w.pages.setCurrentIndex(1)
            w.sync_disk()
            self.assertTrue(w.mount_btn.isHidden())
            rows = [dict(Name=name, Size=size, IsDir=folder, ModTime="")
                    for name, size, folder in [("big", 10240, False), ("small", 900, False), ("dir", 0, True)]]
            w.display([], rows)
            w.tree.sortItems(1, Qt.AscendingOrder)
            items = [w.tree.topLevelItem(i) for i in range(3)]
            self.assertEqual([item.text(0) for item in items], ["dir", "small", "big"])
            w.folder_search.setText("BIG")
            self.assertTrue(items[1].isHidden())
            self.assertFalse(items[2].isHidden())
            w.display(["dir"], [])
            self.assertTrue(w.previous_folder.isEnabled())
            w.show_servers()
            self.assertFalse(w.history)
            w.timer.stop()
            w.deleteLater()
            app.processEvents()
