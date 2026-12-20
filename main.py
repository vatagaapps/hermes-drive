from language import tr
import language
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import sys

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFileDialog, QFrame, QGridLayout, QHeaderView, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QPushButton, QStackedWidget, QStyle, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget, QMenu, QSystemTrayIcon,
)
from appearance import brand, label, theme
from drive import Drive, PROFILE, scan, fuse_t_available
from profiles import Profiles
from servers import Servers


MAC = sys.platform == "darwin"
if MAC:
    import mac_dock


def button(label, action):
    b = QPushButton(label)
    b.clicked.connect(lambda: action())
    return b


class Window(Servers, QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Hermes Drive")
        self.setObjectName("window")
        if MAC:
            self.resize(590, 525)
        else:
            self.resize(800, 580)
            hints = QApplication.styleHints()
            self.setStyleSheet(theme(self.palette().window().color().lightness() < 128))
            hints.colorSchemeChanged.connect(lambda scheme: self.setStyleSheet(theme(scheme == Qt.ColorScheme.Dark)))
        self.pool = ThreadPoolExecutor(1)
        self.future = self.process = self.drive = None
        self.store = Profiles(PROFILE)
        language.language = self.store.language
        self.saved = {}
        self.server_name = QLineEdit()
        self.server_name.setPlaceholderText(tr("Название сервера (необязательно)"))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 20)
        layout.setSpacing(16)
        self.connection = label(tr("●  Нет подключения"), "offline")
        if MAC:
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(0)
        else:
            header = QHBoxLayout()
            header.setSpacing(10)
            header.addWidget(brand())
            header.addWidget(label("Hermes Drive", "brand"))
            header.addStretch()
            header.addWidget(self.connection)
            layout.addLayout(header)
        self.notice = QWidget()
        notice = QHBoxLayout(self.notice)
        notice.setContentsMargins(0, 0, 0, 0)
        info = QLabel(tr("FUSE-T не найден. Он нужен для диска в Finder. ") +
                      tr("Просмотр и передача файлов доступны без него."))
        info.setWordWrap(True)
        notice.addWidget(info, 1)
        notice.addWidget(button(tr("Сайт FUSE-T ↗"), self.open_installer))
        notice.addWidget(button(tr("Проверить снова"), self.recheck))
        layout.addWidget(self.notice)
        self.notice.setVisible(not fuse_t_available())
        self.pages = QStackedWidget()
        layout.addWidget(self.pages)
        self.status = label(tr("Для подключения нужны доступ по SSH и поддержка SFTP."), "quiet")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        if MAC:
            import mac_ui
            notice.setContentsMargins(12, 10, 12, 8)
            self.status.setText(tr("Точка в пути означает домашнюю папку на сервере."))
            self.status.setMargin(8)
            self.status.setAlignment(Qt.AlignCenter)
            mac_ui.setup_form(self)
            mac_ui.setup_browser(self)
            self.pages.currentChanged.connect(self.resize_page)
        else:
            self.setup_form()
            self.setup_browser()
        self.setup_servers(layout)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(150)
        self.setup_tray()

    def resize_page(self, index):
        if self.isMaximized() or self.isFullScreen():
            return
        if index == 2:
            self.resize(785, 440)
        elif index:
            self.resize(850, 530)
        else:
            self.resize(590, 525)

    def open_installer(self):
        if not QDesktopServices.openUrl(QUrl("https://www.fuse-t.org/")):
            QMessageBox.information(self, "FUSE-T", tr("Откройте https://www.fuse-t.org/ в браузере."))

    def recheck(self):
        ready = fuse_t_available()
        self.notice.setVisible(not ready)
        if ready:
            self.status.setText(tr("FUSE-T найден. Теперь можно подключить диск."))
        else:
            self.status.setText(tr("Установите FUSE-T с сайта разработчика и нажмите «Проверить снова»."))
        return ready

    def setup_tray(self):
        self.tray = None
        if sys.platform != "darwin" or not QSystemTrayIcon.isSystemTrayAvailable():
            return
        pixmap = QPixmap(44, 44)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(Qt.black)
        for x in (7, 30):
            painter.drawRoundedRect(x, 4, 7, 25, 2, 2)
        painter.drawRect(12, 13, 20, 6)
        painter.drawRoundedRect(4, 33, 36, 6, 3, 3)
        painter.end()
        pixmap.setDevicePixelRatio(2)
        icon = QIcon(pixmap)
        icon.setIsMask(True)
        self.tray = QSystemTrayIcon(icon, self)
        self.tray.setToolTip("Hermes Drive")
        self.menu = QMenu(self)
        self.indicator = self.menu.addAction(tr("Нет подключения"))
        self.indicator.setEnabled(False)
        self.menu.addSeparator()
        self.show_action = self.menu.addAction(tr("Открыть Hermes Drive"), self.show_window)
        self.menu.addAction(tr("Серверы Hermes"), lambda: (self.show_window(), self.show_servers()))
        self.menu.addAction(tr("Настройки…"), lambda: (self.show_window(), self.preferences()))
        self.menu.addAction(tr("Монтировать избранные"), self.mount_favorites)
        self.finder_action = self.menu.addAction(tr("Показать в Finder"), self.open_disk)
        self.disk_action = self.menu.addAction(tr("Монтировать"), self.tray_mount)
        self.menu.addSeparator()
        self.menu.addAction(tr("Завершить Hermes Drive"), self.quit_app)
        self.menu.aboutToShow.connect(self.update_menu)
        self.tray.setContextMenu(self.menu)
        self.tray.show()
        if self.tray.isVisible():
            QApplication.instance().setQuitOnLastWindowClosed(False)


    def update_menu(self):
        mounted = self.process is not None and self.open_btn.isEnabledTo(self.pages)
        state = tr("Диск подключён") if mounted else tr("Диск не подключён")
        self.indicator.setText(state if self.drive else tr("Томов подключено: ") + str(sum(i["ready"] for i in self.mounts.values())))
        self.finder_action.setEnabled(mounted and not self.future)
        self.disk_action.setText(tr("Отключить диск") if self.process else tr("Монтировать"))
        self.disk_action.setEnabled(bool(self.drive and not self.future))

    def show_window(self):
        if MAC and self.tray:
            mac_dock.set_visible(True)
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def tray_mount(self):
        self.show_window()
        if self.drive and not self.future:
            self.toggle_mount()

    def quit_app(self):
        if self.future or self.mounts:
            self.show_window()
            self.status.setText(tr("Завершите операции и отключите диск перед выходом"))
            return
        if self.tray:
            self.tray.hide()
        self.pool.shutdown()
        QApplication.quit()



    def setup_form(self):
        page = QWidget()
        self.pages.addWidget(page)
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(14)
        box.addWidget(label(tr("Подключение по SSH"), "title"))
        self.fields = {}

        def panel():
            card = QFrame()
            card.setObjectName("panel")
            grid = QGridLayout(card)
            grid.setContentsMargins(20, 17, 20, 19)
            grid.setHorizontalSpacing(14)
            grid.setVerticalSpacing(7)
            grid.setColumnStretch(0, 1)
            box.addWidget(card)
            return grid

        def field(grid, row, col, name, caption, default="", hint="", span=1):
            edit = QLineEdit(self.saved.get(name, default))
            edit.setPlaceholderText(hint)
            edit.setAccessibleName(caption)
            grid.addWidget(label(caption, "caption"), row, col, 1, span)
            grid.addWidget(edit, row + 1, col, 1, span)
            self.fields[name] = edit

        server = panel()
        server.setColumnStretch(1, 1)
        field(server, 0, 0, "host", tr("Сервер"), hint=tr("IP-адрес или имя хоста"), span=2)
        field(server, 0, 2, "port", tr("Порт"), "22")
        self.fields["port"].setFixedWidth(100)
        server.setRowMinimumHeight(2, 5)
        field(server, 3, 0, "user", tr("Пользователь"), hint=tr("Имя для входа по SSH"))
        server.addWidget(label(tr("Способ входа"), "caption"), 3, 1, 1, 2)
        self.mode = QComboBox()
        self.mode.addItems([tr("Пароль"), tr("Закрытый ключ из файла"), tr("SSH-агент")])
        server.addWidget(self.mode, 4, 1, 1, 2)
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        self.password.setPlaceholderText(tr("Не сохраняется на диске"))
        self.password.returnPressed.connect(self.connect_drive)
        auth = label(tr("Пароль"), "caption")
        server.addWidget(auth, 6, 0, 1, 3)
        server.addWidget(self.password, 7, 0, 1, 3)
        self.fields["key"] = QLineEdit(self.saved.get("key", ""))
        choose = button(tr("Выбрать…"), self.pick_key)
        server.addWidget(self.fields["key"], 7, 0, 1, 2)
        server.addWidget(choose, 7, 2)

        def change_mode(index):
            auth.setVisible(index != 2)
            auth.setText(tr("Пароль") if index == 0 else tr("Закрытый ключ"))
            server.setRowMinimumHeight(5, 5 if index != 2 else 0)
            self.password.setVisible(index == 0)
            self.fields["key"].setVisible(index == 1)
            choose.setVisible(index == 1)

        self.mode.setCurrentIndex(self.saved.get("mode", 0))
        self.mode.currentIndexChanged.connect(change_mode)
        change_mode(self.mode.currentIndex())
        paths = panel()
        paths.setColumnStretch(1, 2)
        field(paths, 0, 0, "root", tr("Папка на сервере"), ".")
        field(paths, 0, 1, "target", tr("Локальный диск"), "H:" if os.name == "nt" else str(Path.home() / "Hermes Drive"))
        if os.name != "nt":
            paths.addWidget(button(tr("Выбрать…"), self.pick_target), 1, 2)
        box.addStretch()
        bottom = QHBoxLayout()
        bottom.addWidget(label(tr("«.» — домашняя папка на сервере"), "quiet"))
        bottom.addStretch()
        submit = button(tr("Сохранить и подключиться"), self.connect_drive)
        submit.setObjectName("primary")
        bottom.addWidget(submit)
        box.addLayout(bottom)

    def pick_target(self):
        path = QFileDialog.getExistingDirectory(self, tr("Пустая папка для диска"), str(Path.home()))
        if path:
            self.fields["target"].setText(path)

    def pick_key(self):
        path = QFileDialog.getOpenFileName(self, tr("Закрытый ключ"), str(Path.home() / ".ssh"))[0]
        if path:
            self.fields["key"].setText(path)
            self.mode.setCurrentIndex(1)

    def setup_browser(self):
        page = QWidget()
        self.pages.addWidget(page)
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(12)
        bar = QHBoxLayout()
        bar.addWidget(label(tr("Файлы"), "title"))
        bar.addStretch()
        self.disk_state = label(tr("Диск отключён"), "quiet")
        bar.addWidget(self.disk_state)
        box.addLayout(bar)
        self.mount_btn = button(tr("Монтировать"), self.toggle_mount)
        self.open_btn = button(tr("Открыть диск"), self.open_disk)
        self.open_btn.setEnabled(False)
        self.account = button(tr("‹  Серверы"), self.disconnect_drive)
        bar.addWidget(self.mount_btn)
        bar.addWidget(self.open_btn)
        bar.addWidget(self.account)
        self.location = QLabel()
        self.location.setTextFormat(Qt.PlainText)
        nav = QHBoxLayout()
        self.up = button(tr("↑  Выше"), lambda: self.refresh(self.parts[:-1]))
        nav.addWidget(self.up)
        nav.addWidget(self.location, 1)
        nav.addWidget(button(tr("Обновить"), self.refresh))
        box.addLayout(nav)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([tr("Имя"), tr("Размер"), tr("Изменено")])
        self.tree.setRootIsDecorated(False)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.setColumnWidth(2, 160)
        self.tree.setColumnWidth(1, 110)
        self.tree.itemDoubleClicked.connect(self.activate)
        box.addWidget(self.tree)
        actions = QHBoxLayout()
        box.addLayout(actions)
        actions.addStretch()
        self.download_btn = button(tr("↓  Скачать"), self.download)
        self.download_btn.setEnabled(False)
        self.tree.itemSelectionChanged.connect(self.update_download)
        actions.addWidget(self.download_btn)
        upload = button(tr("↑  Загрузить…"), self.upload)
        upload.setObjectName("primary")
        actions.addWidget(upload)

    def update_download(self):
        selected = self.tree.selectedItems()
        self.download_btn.setEnabled(bool(selected and not selected[0].data(0, Qt.UserRole)))

    def set_connected(self, connected):
        self.connection.setText(tr("●  SSH подключён") if connected else tr("●  Нет подключения"))
        self.connection.setObjectName("online" if connected else "offline")
        self.connection.style().polish(self.connection)

    def job(self, message, work, done, failed=None):
        self.failed = failed
        self.status.setText(message)
        self.pages.setEnabled(False)
        self.done = done
        self.future = self.pool.submit(work)

    def tick(self):
        if self.future and self.future.done():
            future, self.future = self.future, None
            self.pages.setEnabled(True)
            try:
                done, self.done = self.done, None
                done(future.result())
            except Exception as exc:
                if self.failed:
                    self.failed(exc)
                else:
                    self.status.setText(tr("Операция не выполнена"))
                    QMessageBox.warning(self, "Hermes Drive", str(exc))
        self.poll_disks()

    def connect_drive(self):
        p = {k:v.text().strip() for k,v in self.fields.items()}
        p["mode"] = self.mode.currentIndex()
        if not all(p[k] for k in ("host", "port", "user", "root", "target")):
            self.status.setText(tr("Заполните адрес, порт, пользователя и пути"))
            return
        p["name"] = self.server_name.text().strip()
        try:
            password = self.secret(p, manual=True)
            if password is None:
                return
        except Exception as exc:
            self.status.setText(str(exc))
            return

        def verify(result):
            pin, fingerprint = result
            if all(self.saved.get(k) == p[k] for k in ("host", "port")):
                if pin != self.saved["pin"]:
                    raise ValueError(tr("Ключ сервера изменился. Подключение заблокировано."))
            elif QMessageBox.question(self, tr("Ключ сервера"),
                    tr("Сверьте отпечаток с администратором {}\n\n{}\n\nДоверять ключу?").format(p["host"], fingerprint),
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                self.status.setText(tr("Подключение отменено"))
                return
            p["pin"] = pin

            def login():
                drive = Drive(p, password)
                return drive, drive.listing([])

            def connected(result):
                drive, rows = result
                self.current = self.store.put(self.current, p)
                self.errors.pop(self.current, None)
                self.sync_disk()
                self.saved = p
                self.password.clear()
                self.drive = drive
                self.pages.setCurrentIndex(1)
                self.display([], rows)

            self.job(tr("Проверка SFTP…"), login, connected)

        self.job(tr("Проверка ключа SSH…"), lambda: scan(p["host"], p["port"]), verify)

    def disconnect_drive(self):
        self.set_connected(False)
        self.show_servers()

    def refresh(self, parts=None):
        parts = self.parts if parts is None else parts
        self.job(tr("Чтение каталога…"), lambda: self.drive.listing(parts),
                 lambda rows: self.display(parts, rows))

    def display(self, parts, rows):
        self.parts = parts
        self.set_connected(True)
        if MAC:
            host = self.saved["host"]
            self.home.setText(self.home.fontMetrics().elidedText(host, Qt.ElideMiddle, 115))
            self.home.setToolTip(tr("Корневая папка · ") + host)
        self.up.setEnabled(bool(parts))
        root = self.saved["root"].rstrip("/")
        path = self.saved["host"] + "   ·   " + ("/".join([root, *parts]) or "/")
        self.location.setToolTip(path)
        self.location.setText(self.location.fontMetrics().elidedText(path, Qt.ElideMiddle, max(260, self.width()-320)))
        self.tree.clear()
        for row in sorted(rows, key=lambda r: (not r["IsDir"], r["Name"].casefold())):
            folder = row["IsDir"]
            size = "" if folder else self.locale().formattedDataSize(row["Size"])
            item = QTreeWidgetItem([row["Name"], size, row["ModTime"][:16].replace("T", " ")])
            item.setIcon(0, self.style().standardIcon(QStyle.SP_DirIcon if folder else QStyle.SP_FileIcon))
            item.setData(0, Qt.UserRole, folder)
            self.tree.addTopLevelItem(item)
        if MAC:
            self.tree.setFocus()
        self.status.setText(tr("Объектов в каталоге — {}").format(len(rows)))

    def activate(self, item, column):
        if item.data(0, Qt.UserRole):
            self.refresh(self.parts + [item.text(0)])
        else:
            self.download()

    def download(self):
        item = self.tree.currentItem()
        if not item or item.data(0, Qt.UserRole):
            self.status.setText(tr("Выберите файл для скачивания"))
            return
        name = item.text(0)
        path = QFileDialog.getSaveFileName(self, tr("Скачать под новым именем"), Path(name).name)[0]
        if path:
            if os.path.lexists(path):
                self.status.setText(tr("Файл уже существует. Выберите новое имя."))
                return
            self.job(tr("Скачивание…"), lambda: self.drive.transfer(self.parts + [name], path, False),
                     lambda _: self.status.setText(tr("Сохранено · ") + path))

    def upload(self):
        path = QFileDialog.getOpenFileName(self, tr("Загрузить файл"))[0]
        if path:
            self.job(tr("Загрузка…"), lambda: self.drive.transfer(self.parts + [Path(path).name], path, True),
                     lambda _: self.refresh())

    def toggle_mount(self):
        if self.process:
            self.stop_disk(self.current)
        elif MAC and not self.recheck():
            return
        else:
            try:
                self.start_disk(self.current, self.saved, drive=self.drive)
            except ValueError as exc:
                self.status.setText(str(exc))

    def open_disk(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.abspath(self.target + os.sep)))

    def closeEvent(self, event):
        if self.tray and self.tray.isVisible():
            event.ignore()
            self.hide()
            if MAC:
                mac_dock.set_visible(False)
            return
        if self.future or self.mounts:
            event.ignore()
            self.status.setText(tr("Дождитесь завершения операции и отключите диск перед выходом"))
        else:
            self.pool.shutdown()
            event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setApplicationName("Hermes Drive")
    window = Window()
    window.show()
    sys.exit(app.exec())
