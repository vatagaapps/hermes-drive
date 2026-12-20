import ast
from pathlib import Path
from string import Formatter
from tempfile import TemporaryDirectory
import unittest

import language
from profiles import Profiles


class Localization(unittest.TestCase):
    def test_defaults_and_preferences(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "profile.json"
            self.assertEqual(Profiles(path).language, "en")
            for code in language.LANGUAGES:
                prefs = Profiles(path)
                prefs.language = code
                prefs.save()
                self.assertEqual(Profiles(path).language, code)

    def test_catalogs(self):
        texts = set()
        for source in Path(__file__).parent.glob("*.py"):
            for node in ast.walk(ast.parse(source.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "tr":
                    if isinstance(node.args[0], ast.Constant):
                        texts.add(ast.literal_eval(node.args[0]))
        self.assertGreater(len(texts), 100)
        self.assertEqual(len(language.LANGUAGES), 9)
        for code in language.LANGUAGES:
            if code == "en":
                continue
            catalog = language.catalog(code)
            self.assertEqual(set(catalog), texts, code)
            for source, target in catalog.items():
                self.assertTrue(target.strip())
                self.assertEqual(self.fields(source), self.fields(target), (code, source))

    @staticmethod
    def fields(text):
        return [field for _, field, _, _ in Formatter().parse(text) if field is not None]

    def test_settings_and_restart(self):
        from unittest.mock import patch
        from main import QApplication, Window
        from PySide6.QtWidgets import QDialog, QComboBox
        app = QApplication.instance() or QApplication([])
        self.addCleanup(setattr, language, "language", language.language)
        with TemporaryDirectory() as tmp, patch("main.PROFILE", Path(tmp) / "profile.json"), patch.object(Window, "setup_tray"):
            for code in language.LANGUAGES:
                def choose(dialog):
                    combo = dialog.findChild(QComboBox)
                    self.assertEqual(combo.count(), len(language.LANGUAGES))
                    combo.setCurrentIndex(combo.findData(code))
                    return QDialog.Accepted

                window = Window()
                with patch.object(QDialog, "exec", choose):
                    window.preferences()
                self.assertEqual(language.language, code)
                self.assertEqual(window.browse_btn.text(), language.tr("Connect"))
                self.assertEqual(window.servers.headerItem().text(0), language.tr("Server"))
                self.assertEqual(window.mode.itemText(1), language.tr("Private key file"))
                window.close()
                restarted = Window()
                restarted.show()
                app.processEvents()
                self.assertEqual(language.language, code)
                self.assertEqual(restarted.browse_btn.text(), language.tr("Connect"))
                restarted.edit_new()
                self.assertEqual(restarted.mode.itemText(0), language.tr("Password"))
                restarted.close()
