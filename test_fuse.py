import sys
import unittest
from unittest.mock import patch
from drive import fuse_t_available


class FuseCheck(unittest.TestCase):
    @patch("drive.sys.platform", "darwin")
    def test_missing_or_incomplete(self):
        with patch("drive.Path.is_file", return_value=False):
            self.assertFalse(fuse_t_available())
        with patch("drive.Path.is_file", return_value=True), patch("drive.os.access", side_effect=[True, False]):
            self.assertFalse(fuse_t_available())

    @patch("drive.sys.platform", "linux")
    def test_other_platform(self):
        self.assertTrue(fuse_t_available())

    @unittest.skipUnless(sys.platform == "darwin", "macOS")
    def test_window(self):
        from main import QApplication, Window
        app = QApplication.instance() or QApplication([])
        with patch("main.fuse_t_available", return_value=False) as check:
            window = Window()
            self.assertFalse(window.notice.isHidden())
            window.toggle_mount()
            self.assertIsNone(window.future)
            self.assertTrue(window.pages.isEnabled())
            check.return_value = True
            self.assertTrue(window.recheck())
            self.assertTrue(window.notice.isHidden())
            check.return_value = False
            window.toggle_mount()
            self.assertFalse(window.notice.isHidden())
            window.close()
