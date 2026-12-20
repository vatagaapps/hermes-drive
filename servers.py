from language import tr
import os
from pathlib import Path
import sys
import tempfile

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QKeySequence
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QTreeWidget,
    QTreeWidgetItem, QHeaderView, QDialog, QDialogButtonBox, QFormLayout,
    QComboBox, QCheckBox, QMessageBox, QInputDialog, QLineEdit, QMenuBar,
)
from drive import Drive, fuse_t_available, unmount
from profiles import AGENT, key_locked, login_item
from appearance import brand


def btn(title, action):
    b = QPushButton(title)
    b.clicked.connect(lambda: action())
    return b


class Servers:
    def setup_servers(self, layout):
        self.mounts = {}
        self.pending = []
        self.errors = {}
        self.current = None
        self.tray = None
        page = QWidget()
        self.pages.addWidget(page)
        box = QVBoxLayout(page)
        box.setContentsMargins(18, 16, 18, 4)
        top = QHBoxLayout()
        top.addWidget(brand())
        top.addWidget(QLabel(tr("<h3>Серверы Hermes</h3>")))
        top.addStretch()
        top.addWidget(btn(tr("Настройки…"), self.preferences))
        box.addLayout(top)
        self.servers = QTreeWidget()
        self.servers.setRootIsDecorated(False)
        self.servers.setAlternatingRowColors(True)
        self.servers.setStyleSheet("QTreeWidget::item { min-height: 30px; }")
        self.servers.setHeaderLabels([tr("Сервер"), tr("Папка"), tr("Избранное"), tr("Диск")])
        self.servers.header().setStretchLastSection(False)
        self.servers.header().setSectionResizeMode(0, QHeaderView.Stretch)
        for i, width in enumerate((145, 96, 125), 1):
            self.servers.setColumnWidth(i, width)
        self.servers.itemSelectionChanged.connect(self.selection)
        self.servers.itemClicked.connect(self.favorite_changed)
        self.servers.itemDoubleClicked.connect(lambda item, col: self.visit() if col != 2 else None)
        box.addWidget(self.servers, 1)
        self.empty = QLabel(tr("Добавьте первый сервер для подключения по SSH."))
        self.empty.setAlignment(Qt.AlignCenter)
        box.addWidget(self.empty, 1)
        bar = QHBoxLayout()
        box.addLayout(bar)
        bar.addWidget(btn(tr("Добавить…"), self.edit_new))
        self.edit_btn = btn(tr("Изменить…"), self.edit)
        self.delete_btn = btn(tr("Удалить"), self.remove)
        self.default_btn = btn(tr("По умолчанию"), self.set_default)
        for b in (self.edit_btn, self.delete_btn, self.default_btn):
            bar.addWidget(b)
        bar.addStretch()
        self.browse_btn = btn(tr("Подключиться"), self.visit)
        self.browse_btn.setDefault(True)
        self.volume_btn = btn(tr("Монтировать"), self.volume)
        bar.addWidget(self.volume_btn)
        bar.addWidget(self.browse_btn)
        self.back = btn(tr("‹  Серверы"), self.show_servers)
        self.pages.widget(0).layout().insertWidget(0, self.back, 0, Qt.AlignLeft)
        if sys.platform != "darwin":
            self.pages.widget(0).layout().insertWidget(1, self.server_name)
        self.menu_bar = QMenuBar(self)
        layout.setMenuBar(self.menu_bar)
        menu = self.menu_bar.addMenu("Hermes Drive")
        menu.addAction(tr("Серверы Hermes"), self.show_servers).setShortcut(QKeySequence("Ctrl+1"))
        menu.addAction(tr("Закрыть окно"), self.close).setShortcut(QKeySequence.Close)
        prefs = menu.addAction(tr("Настройки…"), self.preferences)
        prefs.setMenuRole(QAction.PreferencesRole)
        prefs.setShortcut(QKeySequence("Ctrl+,"))
        menu.addAction(tr("Монтировать избранные"), self.mount_favorites)
        quit_action = menu.addAction(tr("Завершить Hermes Drive"), self.quit_app)
        quit_action.setMenuRole(QAction.QuitRole)
        quit_action.setShortcut(QKeySequence.Quit)
        self.show_servers()
        if self.store.startup():
            QTimer.singleShot(0, lambda: self.enqueue(self.store.startup()))

    def selected(self):
        item = self.servers.currentItem()
        return item.data(0, Qt.UserRole) if item else None

    def selection(self):
        key = self.selected()
        mounted = key in self.mounts
        self.edit_btn.setEnabled(bool(key and not mounted))
        self.delete_btn.setEnabled(bool(key and not mounted))
        self.default_btn.setEnabled(bool(key and key != self.store.default))
        self.browse_btn.setEnabled(bool(key))
        self.volume_btn.setEnabled(bool(key))
        self.volume_btn.setText(tr("Отключить диск") if mounted else tr("Монтировать"))
        if self.pages.currentIndex() == 2 and key and not self.future:
            p = self.store.servers[key]
            self.status.setText(self.errors.get(key) or p["user"] + "@" + p["host"] + "  →  " + p["target"])

    def reload_servers(self, key=None):
        key = key or self.selected() or self.store.default
        self.servers.blockSignals(True)
        self.servers.clear()
        for uid, p in self.store.servers.items():
            name = p["name"] or p["host"]
            if uid == self.store.default:
                name += "  ·  " + tr("По умолчанию")
            state = tr("Отключён")
            if uid in self.mounts:
                state = tr("Подключён") if self.mounts[uid]["ready"] else tr("Подключение…")
            elif uid in self.errors:
                state = tr("Ошибка")
            item = QTreeWidgetItem([name, p["root"], "", state])
            item.setToolTip(0, p["user"] + "@" + p["host"])
            item.setToolTip(3, self.errors.get(uid, p["target"]))
            item.setData(0, Qt.UserRole, uid)
            item.setText(2, "★" if p["favorite"] else "☆")
            item.setTextAlignment(2, Qt.AlignCenter)
            self.servers.addTopLevelItem(item)
            if uid == key:
                self.servers.setCurrentItem(item)
        self.servers.blockSignals(False)
        self.empty.setVisible(not self.store.servers)
        self.servers.setVisible(bool(self.store.servers))
        self.selection()

    def show_servers(self):
        if self.future:
            return
        self.password.clear()
        self.set_connected(False)
        self.drive = None
        self.tree.clear()
        self.pages.setCurrentIndex(2)
        self.status.setText(tr("Выберите сервер или добавьте новый."))
        self.reload_servers(self.current or self.store.default)
        self.current = None
        self.sync_disk()

    def favorite_changed(self, item, col):
        if col == 2:
            p = self.store.servers[item.data(0, Qt.UserRole)]
            p["favorite"] = not p["favorite"]
            item.setText(2, "★" if p["favorite"] else "☆")
            self.store.save()

    def set_default(self):
        self.store.default = self.selected()
        self.store.save()
        self.reload_servers()

    def remove(self):
        key = self.selected()
        if key and key not in self.mounts and QMessageBox.question(self, tr("Удалить сервер?"),
                tr("Будет удалён только локальный профиль."), QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            self.store.remove(key)
            self.show_servers()

    def edit_new(self):
        self.prepare(None)

    def edit(self):
        self.prepare(self.selected())

    def prepare(self, key):
        self.current = key
        self.saved = p = self.store.servers.get(key, {})
        self.server_name.setText(p.get("name", ""))
        target = "H:" if os.name == "nt" else str(Path.home() / "Hermes Drive")
        if not key and self.store.servers and os.name != "nt":
            n = 2
            while any(s["target"] == f"{target} {n}" for s in self.store.servers.values()):
                n += 1
            target += " " + str(n)
        for name, edit in self.fields.items():
            edit.setText(p.get(name, dict(port="22", root=".", target=target).get(name, "")))
        self.mode.setCurrentIndex(p.get("mode", 1))
        self.password.clear()
        self.pages.setCurrentIndex(0)
        self.status.setText(tr("Профиль сохранится после успешного входа."))
        self.fields["host"].setFocus()

    def visit(self):
        key = self.selected()
        if not key or self.future:
            return
        if key in self.mounts:
            self.current = key
            self.saved = self.store.servers[key]
            self.drive = self.mounts[key]["drive"]
            self.pages.setCurrentIndex(1)
            self.sync_disk()
            self.refresh([])
        else:
            self.prepare(key)
            if self.saved["mode"] == 0:
                self.password.setFocus()
            else:
                self.connect_drive()

    def preferences(self):
        if self.future:
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(tr("Настройки Hermes Drive"))
        form = QFormLayout(dlg)
        form.setVerticalSpacing(14)
        lang = QComboBox()
        lang.addItems([tr("Русский"), "English"])
        lang.setCurrentIndex(int(self.store.language == "en"))
        form.addRow(tr("Язык после перезапуска"), lang)
        manage = btn(tr("Управление серверами…"), lambda: (dlg.reject(), self.show_servers()))
        form.addRow(tr("Серверы Hermes"), manage)
        login = QCheckBox(tr("Открывать Hermes Drive при входе в macOS"))
        login.setChecked(AGENT.exists())
        if sys.platform == "darwin":
            form.addRow(login)
        default = QCheckBox(tr("Монтировать сервер по умолчанию"))
        favorites = QCheckBox(tr("Монтировать избранные тома"))
        default.setChecked(self.store.auto)
        favorites.setChecked(self.store.favorites)
        form.addRow(tr("При запуске"), default)
        form.addRow("", favorites)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText(tr("Сохранить"))
        buttons.button(QDialogButtonBox.Cancel).setText(tr("Отмена"))
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        form.addRow(buttons)
        if dlg.exec():
            try:
                if sys.platform == "darwin" and login.isChecked() != AGENT.exists():
                    login_item(login.isChecked())
                self.store.language = ("ru","en")[lang.currentIndex()]
                self.store.auto = default.isChecked()
                self.store.favorites = favorites.isChecked()
                self.store.save()
            except OSError as exc:
                QMessageBox.warning(self, "Hermes Drive", str(exc))

    def mount_favorites(self):
        if not self.future:
            self.show_window()
            self.show_servers()
            self.enqueue([k for k,p in self.store.servers.items() if p["favorite"]])

    def volume(self):
        if self.selected() in self.mounts:
            self.stop_disk(self.selected())
        else:
            self.enqueue([self.selected()])

    def enqueue(self, keys):
        if self.future or self.pending:
            return
        self.pending = [k for k in keys if k in self.store.servers and k not in self.mounts]
        if not self.pending:
            self.status.setText(tr("Нет новых томов для подключения."))
        self.next_volume()

    def next_volume(self):
        if self.future or not self.pending:
            return
        if not fuse_t_available():
            self.pending.clear()
            self.recheck()
            return
        key = self.pending.pop(0)
        p = self.store.servers[key]
        try:
            secret = self.secret(p)
            if secret is None:
                QTimer.singleShot(0, self.next_volume)
                return
            self.start_disk(key, p, secret)
        except Exception as exc:
            self.mount_error(key, exc)

    def secret(self, p, manual=False):
        if p["mode"] == 0 and manual:
            return self.password.text()
        if p["mode"] == 2 or (p["mode"] == 1 and not key_locked(p["key"])):
            return ""
        title = tr("Пароль") if p["mode"] == 0 else tr("Кодовая фраза ключа")
        value, ok = QInputDialog.getText(self, title, p["user"] + "@" + p["host"], QLineEdit.Password)
        return value if ok else None

    def start_disk(self, key, p, secret="", drive=None):
        target = p["target"]
        for info in self.mounts.values():
            a, b = (Path(t).absolute() for t in (target, info["target"]))
            if a == b or a in b.parents or b in a.parents:
                raise ValueError(tr("Выберите отдельную папку для каждого диска."))

        def mount():
            session = drive or Drive(p, secret)
            if not drive:
                session.listing([])
            log = tempfile.TemporaryFile()
            try:
                process = session.mount(target, log)
            except Exception:
                log.close()
                raise
            return dict(process=process, log=log, target=target, drive=session,
                        ready=False, reveal=drive is not None)

        def started(info):
            self.errors.pop(key, None)
            self.mounts[key] = info
            self.sync_disk()
            self.reload_servers()
            self.next_volume()

        self.job(tr("Монтирование…"), mount, started, lambda exc: self.mount_error(key, exc))

    def mount_error(self, key, exc):
        self.errors[key] = str(exc)
        self.reload_servers(key)
        self.status.setText(str(exc))
        QTimer.singleShot(0, self.next_volume)

    def stop_disk(self, key):
        info = self.mounts[key]
        if QMessageBox.question(self, tr("Отключение"), tr("Все файлы закрыты и запись завершена?"),
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            self.job(tr("Отключение диска…"), lambda: unmount(info["process"], info["target"]), lambda _: None)

    def sync_disk(self):
        info = self.mounts.get(self.current)
        self.process = info["process"] if info else None
        self.target = info["target"] if info else ""
        self.mount_btn.setText(tr("Отключить диск") if info else tr("Монтировать"))
        self.open_btn.setEnabled(bool(info and info["ready"]))
        self.disk_state.setText((tr("Диск подключён") if info["ready"] else tr("Подключение…")) if info else tr("Диск отключён"))

    def poll_disks(self):
        for key, info in list(self.mounts.items()):
            process = info["process"]
            if process.poll() is not None:
                with info["log"] as log:
                    log.seek(0)
                    error = log.read().decode(errors="replace")[-500:]
                del self.mounts[key]
                if process.returncode and error:
                    self.errors[key] = error
                self.sync_disk()
                self.reload_servers()
                self.status.setText(self.errors.get(key, tr("Диск отключён")))
            elif not info["ready"] and os.path.ismount(info["target"] + os.sep):
                info["ready"] = True
                self.sync_disk()
                self.reload_servers()
                if self.current == key:
                    self.status.setText(tr("Диск подключён") + " · " + info["target"])
                if info["reveal"] and sys.platform == "darwin":
                    QDesktopServices.openUrl(QUrl.fromLocalFile(info["target"]))
