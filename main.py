from language import tr
import language
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import sys

if __name__ == "__main__" and sys.platform == "darwin":
    # Keep the source entry point consistent with the packaged macOS app.
    launcher = Path(__file__).resolve().with_name("Hermes Drive.command")
    os.execv("/bin/zsh", ["/bin/zsh", str(launcher)])

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFileDialog, QInputDialog, QFrame, QGridLayout, QHeaderView, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QPushButton, QStackedWidget, QStyle, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget, QMenu, QSystemTrayIcon,
)
from appearance import brand, label, theme
from drive import Drive, PROFILE, scan, fuse_t_available, linux_mount_available
from profiles import Profiles, LINUX
from servers import Servers


WINDOWS = os.name == "nt"
if WINDOWS:
    import win_drive
MAC = sys.platform == "darwin"
if MAC:
    import mac_dock


def button(label, action):
    b = QPushButton(label)
    b.clicked.connect(lambda: action())
    return b


class FileItem(QTreeWidgetItem):
    def __lt__(self, other):
        column = self.treeWidget().sortColumn()
        if self.data(0, Qt.UserRole) != other.data(0, Qt.UserRole):
            ascending = self.treeWidget().header().sortIndicatorOrder() == Qt.AscendingOrder
            return self.data(0, Qt.UserRole) == ascending
        return self.data(column, Qt.UserRole + 1) < other.data(column, Qt.UserRole + 1)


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
            if hasattr(hints, "colorSchemeChanged"):
                hints.colorSchemeChanged.connect(lambda scheme: self.setStyleSheet(theme(scheme == Qt.ColorScheme.Dark)))
        if LINUX or WINDOWS:
            self.setWindowIcon(QIcon.fromTheme("hermes-drive", QIcon(brand().pixmap())))
        self.pool = ThreadPoolExecutor(1)
        self.future = self.process = self.drive = None
        self.store = Profiles(PROFILE)
        # Capture stable English captions once, before translating the window.
        language.language = "en"
        self.saved = {}
        self.server_name = QLineEdit()
        self.server_name.setPlaceholderText(tr("Server name (optional)"))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 20)
        layout.setSpacing(16)
        self.connection = label(tr("●  Not connected"), "offline")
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
        info = self.mount_hint = QLabel()
        info.setWordWrap(True)
        notice.addWidget(info, 1)
        if MAC:
            notice.addWidget(button(tr("FUSE-T website ↗"), self.open_installer))
        if WINDOWS:
            notice.addWidget(button("WinFsp ↗", lambda: QDesktopServices.openUrl(QUrl("https://winfsp.dev/rel/"))))
        notice.addWidget(button(tr("Check again"), self.recheck))
        layout.addWidget(self.notice)
        self.notice.setVisible(not (linux_mount_available() if LINUX else win_drive.available() if WINDOWS else fuse_t_available()))
        self.pages = QStackedWidget()
        layout.addWidget(self.pages)
        self.status = label(tr("SSH access and SFTP support are required."), "quiet")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        if MAC:
            import mac_ui
            notice.setContentsMargins(12, 10, 12, 8)
            self.status.setText(tr("A dot in the path refers to your home folder on the server."))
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
        self.bind_captions()
        self.apply_language()

    def bind_captions(self):
        # Only bind static UI strings. User-entered values and file names stay intact.
        self.captions = []
        for cls in (QLabel, QPushButton, QAction):
            for widget in self.findChildren(cls):
                if widget.text() and widget not in (self.location, self.status, getattr(self, "home", None)):
                    self.captions.append((widget.setText, widget.text()))
        for field in self.findChildren(QLineEdit):
            if field.placeholderText():
                self.captions.append((field.setPlaceholderText, field.placeholderText()))
            if field.accessibleName():
                self.captions.append((field.setAccessibleName, field.accessibleName()))
        self.headers = [(tree, [tree.headerItem().text(i) for i in range(tree.columnCount())])
                        for tree in (self.tree, self.servers)]

    def apply_language(self):
        language.language = self.store.language
        for setter, source in self.captions:
            setter(tr(source))
        for tree, headers in self.headers:
            tree.setHeaderLabels([tr(text) for text in headers])
        for i, text in enumerate((tr("Password"), tr("Private key file"), tr("SSH agent"))):
            self.mode.setItemText(i, text)
        if not MAC:
            self.change_mode(self.mode.currentIndex())
        self.mount_hint.setText((tr("Install FUSE 3 and check access to /dev/fuse.") + " " if LINUX else
                                 tr("Install WinFsp to mount a drive.") + " " if WINDOWS else
                                 tr("FUSE-T is required to mount a drive in Finder. ")) +
                                tr("You can still browse and transfer files."))
        self.set_connected(self.drive is not None)
        self.sync_disk()
        if self.tray:
            self.update_menu()
        if self.pages.currentIndex() == 1:
            self.status.setText(tr("Items in folder: {}").format(self.tree.topLevelItemCount()))
            if MAC:
                self.home.setToolTip(tr("Root folder · ") + self.server_title())
        elif self.pages.currentIndex() == 0:
            self.status.setText(tr("The profile will be saved on successful sign-in."))
        else:
            self.status.setText(tr("Select a server or add a new one."))
        self.reload_servers()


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
            QMessageBox.information(self, "FUSE-T", tr("Open https://www.fuse-t.org/ in your browser."))

    def recheck(self):
        if WINDOWS and not LINUX:
            ready = win_drive.available()
            self.notice.setVisible(not ready)
            self.status.setText(tr("Ready to mount.") if ready else tr("Install WinFsp to mount a drive."))
            return ready
        if LINUX:
            ready = linux_mount_available()
            self.notice.setVisible(not ready)
            self.status.setText(tr("Ready to mount.") if ready else tr("Install FUSE 3 and check access to /dev/fuse."))
            return ready
        ready = fuse_t_available()
        self.notice.setVisible(not ready)
        if ready:
            self.status.setText(tr("FUSE-T is available. You can mount the drive."))
        else:
            self.status.setText(tr("Install FUSE-T from the developer’s website and click Check again."))
        return ready

    def setup_tray(self):
        self.tray = None
        if not (MAC or LINUX or WINDOWS) or not QSystemTrayIcon.isSystemTrayAvailable():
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
        self.tray = QSystemTrayIcon(icon if MAC else self.windowIcon(), self)
        if LINUX or WINDOWS:
            self.tray.activated.connect(lambda reason: self.show_window()
                                        if reason == QSystemTrayIcon.Trigger else None)
        self.tray.setToolTip("Hermes Drive")
        self.menu = QMenu(self)
        self.indicator = self.menu.addAction(tr("Not connected"))
        self.indicator.setEnabled(False)
        self.menu.addSeparator()
        self.show_action = self.menu.addAction(tr("Open Hermes Drive"), self.show_window)
        self.menu.addAction(tr("Hermes Agent Servers"), lambda: (self.show_window(), self.show_servers()))
        self.menu.addAction(tr("Settings…"), lambda: (self.show_window(), self.preferences()))
        self.menu.addAction(tr("Mount favorites"), self.mount_favorites)
        self.finder_action = self.menu.addAction(tr("Show in Finder") if MAC else tr("Open drive"), self.open_disk)
        self.disk_action = self.menu.addAction(tr("Mount"), self.tray_mount)
        self.menu.addSeparator()
        self.menu.addAction(tr("Quit Hermes Drive"), self.quit_app)
        self.menu.aboutToShow.connect(self.update_menu)
        self.tray.setContextMenu(self.menu)
        self.tray.show()
        if self.tray.isVisible():
            QApplication.instance().setQuitOnLastWindowClosed(False)


    def update_menu(self):
        mounted = self.process is not None and self.open_btn.isEnabledTo(self.pages)
        state = tr("Drive mounted") if mounted else tr("Drive not mounted")
        self.indicator.setText(state if self.drive else tr("Mounted volumes: ") + str(sum(i["ready"] for i in self.mounts.values())))
        self.finder_action.setEnabled(mounted and not self.future)
        self.disk_action.setText(tr("Unmount") if self.process else tr("Mount"))
        self.disk_action.setEnabled(bool(self.drive and not self.future and not self.saved.get("cloud")))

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
            self.status.setText(tr("Finish operations and unmount all drives before quitting"))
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
        box.addWidget(label(tr("Connect via SSH"), "title"))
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
        field(server, 0, 0, "host", tr("Server"), hint=tr("IP address or hostname"), span=2)
        field(server, 0, 2, "port", tr("Port"), "22")
        self.fields["port"].setFixedWidth(100)
        server.setRowMinimumHeight(2, 5)
        field(server, 3, 0, "user", tr("Username"), hint=tr("SSH username"))
        server.addWidget(label(tr("Authentication"), "caption"), 3, 1, 1, 2)
        self.mode = QComboBox()
        self.mode.addItems([tr("Password"), tr("Private key file"), tr("SSH agent")])
        server.addWidget(self.mode, 4, 1, 1, 2)
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        self.password.setPlaceholderText(tr("Not saved to disk"))
        self.password.returnPressed.connect(self.connect_drive)
        auth = label(tr("Password"), "caption")
        server.addWidget(auth, 6, 0, 1, 3)
        server.addWidget(self.password, 7, 0, 1, 3)
        self.fields["key"] = QLineEdit(self.saved.get("key", ""))
        choose = button(tr("Choose…"), self.pick_key)
        server.addWidget(self.fields["key"], 7, 0, 1, 2)
        server.addWidget(choose, 7, 2)

        def change_mode(index):
            auth.setVisible(index != 2)
            auth.setText(tr("Password") if index == 0 else tr("Private key"))
            server.setRowMinimumHeight(5, 5 if index != 2 else 0)
            self.password.setVisible(index == 0)
            self.fields["key"].setVisible(index == 1)
            choose.setVisible(index == 1)

        self.change_mode = change_mode
        self.mode.setCurrentIndex(self.saved.get("mode", 0))
        self.mode.currentIndexChanged.connect(change_mode)
        change_mode(self.mode.currentIndex())
        paths = panel()
        paths.setColumnStretch(1, 2)
        field(paths, 0, 0, "root", tr("Remote folder"), ".")
        field(paths, 0, 1, "target", tr("Local drive"), "H:" if os.name == "nt" else str(Path.home() / "Hermes Drive"))
        if os.name != "nt":
            paths.addWidget(button(tr("Choose…"), self.pick_target), 1, 2)
        box.addStretch()
        bottom = QHBoxLayout()
        bottom.addWidget(label(tr("“.” refers to your remote home folder"), "quiet"))
        bottom.addStretch()
        submit = button(tr("Save and connect"), self.connect_drive)
        submit.setObjectName("primary")
        bottom.addWidget(submit)
        box.addLayout(bottom)

    def pick_target(self):
        path = QFileDialog.getExistingDirectory(self, tr("Empty folder for the drive"), str(Path.home()))
        if path:
            self.fields["target"].setText(path)

    def pick_key(self):
        path = QFileDialog.getOpenFileName(self, tr("Private key"), str(Path.home() / ".ssh"))[0]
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
        bar.addWidget(label(tr("Files"), "title"))
        bar.addStretch()
        self.disk_state = label(tr("Drive unmounted"), "quiet")
        bar.addWidget(self.disk_state)
        box.addLayout(bar)
        self.mount_btn = button(tr("Mount"), self.toggle_mount)
        self.open_btn = button(tr("Open drive"), self.open_disk)
        self.open_btn.setEnabled(False)
        self.account = button(tr("‹  Servers"), self.disconnect_drive)
        bar.addWidget(self.mount_btn)
        bar.addWidget(self.open_btn)
        bar.addWidget(self.account)
        self.location = QLabel()
        self.location.setTextFormat(Qt.PlainText)
        nav = QHBoxLayout()
        self.history, self.history_index = [], -1
        self.previous_folder = button("←", lambda: self.go_history(-1))
        self.next_folder = button("→", lambda: self.go_history(1))
        nav.addWidget(self.previous_folder)
        nav.addWidget(self.next_folder)
        self.up = button(tr("↑  Up"), lambda: self.refresh(self.parts[:-1]))
        nav.addWidget(self.up)
        nav.addWidget(self.location, 1)
        nav.addWidget(button(tr("Refresh"), self.refresh))
        self.folder_search = QLineEdit()
        self.folder_search.setPlaceholderText(tr("Search this folder"))
        self.folder_search.setClearButtonEnabled(True)
        self.folder_search.textChanged.connect(self.filter_folder)
        nav.addWidget(self.folder_search)
        box.addLayout(nav)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([tr("Name"), tr("Size"), tr("Modified")])
        self.tree.setRootIsDecorated(False)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.setColumnWidth(2, 160)
        self.tree.setColumnWidth(1, 110)
        self.tree.itemDoubleClicked.connect(self.activate)
        self.tree.setSelectionMode(QTreeWidget.ExtendedSelection)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.file_menu)
        self.tree.sortItems(0, Qt.AscendingOrder)
        self.tree.setSortingEnabled(True)
        box.addWidget(self.tree)
        actions = QHBoxLayout()
        box.addLayout(actions)
        self.new_folder_btn = button(tr("New folder…"), self.new_folder)
        self.delete_file_btn = button(tr("Delete"), self.delete_file)
        self.delete_file_btn.setEnabled(False)
        actions.addWidget(self.new_folder_btn)
        actions.addWidget(self.delete_file_btn)
        actions.addStretch()
        self.download_btn = button(tr("↓  Download"), self.download)
        self.download_btn.setEnabled(False)
        self.tree.itemSelectionChanged.connect(self.update_download)
        actions.addWidget(self.download_btn)
        upload = button(tr("↑  Upload…"), self.upload)
        upload.setObjectName("primary")
        actions.addWidget(upload)

    def selected_files(self):
        return [item.text(0) for item in self.tree.selectedItems() if not item.data(0, Qt.UserRole)]

    def selected_folders(self):
        return [item.text(0) for item in self.tree.selectedItems() if item.data(0, Qt.UserRole)]

    def update_download(self):
        count = len(self.selected_files())
        self.download_btn.setEnabled(bool(count))
        if hasattr(self, "delete_file_btn"):
            folders = self.selected_folders()
            self.delete_file_btn.setEnabled(bool(self.saved.get("cloud") if count else folders))
            if not self.future and self.pages.currentIndex() == 1:
                self.status.setText(tr("Selected files: {}").format(count) if count else
                                    tr("Items in folder: {}").format(self.tree.topLevelItemCount()))

    def file_menu(self, point):
        if self.future or not self.drive:
            return
        item = self.tree.itemAt(point)
        if item is None:
            self.tree.clearSelection()
        elif not item.isSelected():
            self.tree.clearSelection()
            self.tree.setCurrentItem(item)
            item.setSelected(True)
        menu = QMenu(self.tree)
        def add_action(control):
            if isinstance(control, QAction):
                menu.addAction(control)
            else:
                menu.addAction(control.text(), control.click)

        if item and item.data(0, Qt.UserRole):
            menu.addAction(tr("Open folder"), lambda: self.activate(item, 0))
        if self.selected_files():
            add_action(self.download_btn)
        if self.delete_file_btn.isEnabled() and item:
            add_action(self.delete_file_btn)
        if menu.actions():
            menu.addSeparator()
        add_action(self.new_folder_btn)
        menu.addAction(tr("Upload…"), self.upload)
        menu.addAction(tr("Refresh"), lambda: self.refresh())
        menu.addSeparator()
        menu.addAction(tr("Select all"), self.tree.selectAll).setEnabled(self.tree.topLevelItemCount() > 0)
        menu.exec(self.tree.viewport().mapToGlobal(point))
        menu.deleteLater()

    def set_connected(self, connected):
        self.connection.setText(tr("●  SSH connected") if connected else tr("●  Not connected"))
        if connected and self.saved.get("cloud"):
            self.connection.clear()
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
                    self.status.setText(tr("Operation failed"))
                    QMessageBox.warning(self, "Hermes Drive", str(exc))
        self.poll_disks()

    def connect_drive(self):
        p = {k:v.text().strip() for k,v in self.fields.items()}
        if WINDOWS:
            p["target"] = p["target"].upper().rstrip("\\/")
            if len(p["target"]) != 2 or p["target"][0] not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" or p["target"][1] != ":":
                self.status.setText(tr("Choose an available drive letter such as H:"))
                return
        p["mode"] = self.mode.currentIndex()
        if not all(p[k] for k in ("host", "port", "user", "root", "target")):
            self.status.setText(tr("Enter the host, port, username and paths"))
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
                    raise ValueError(tr("Server key changed. Connection blocked."))
            elif QMessageBox.question(self, tr("Server key"),
                    tr("Verify this fingerprint with the administrator of {}\n\n{}\n\nTrust this key?").format(p["host"], fingerprint),
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                self.status.setText(tr("Connection canceled"))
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

            self.job(tr("Checking SFTP…"), login, connected)

        self.job(tr("Checking SSH key…"), lambda: scan(p["host"], p["port"]), verify)

    def disconnect_drive(self):
        self.set_connected(False)
        self.show_servers()

    def refresh(self, parts=None):
        parts = self.parts if parts is None else parts
        self.job(tr("Loading folder…"), lambda: self.drive.listing(parts),
                 lambda rows: self.display(parts, rows))

    def go_history(self, step):
        index = self.history_index + step
        if self.future or not 0 <= index < len(self.history):
            return
        parts = self.history[index]
        self.job(tr("Loading folder…"), lambda: self.drive.listing(parts),
                 lambda rows: self.display(parts, rows, history_index=index))

    def filter_folder(self, text):
        query = text.casefold()
        self.tree.clearSelection()
        for index in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(index)
            item.setHidden(query not in item.text(0).casefold())
        count = sum(not self.tree.topLevelItem(i).isHidden() for i in range(self.tree.topLevelItemCount()))
        self.status.setText(tr("Items in folder: {}").format(count))

    def server_title(self):
        return self.saved["name"] if self.saved.get("cloud") else self.saved["host"]

    def display(self, parts, rows, history_index=None):
        self.parts = parts
        self.set_connected(True)
        if history_index is not None:
            self.history_index = history_index
        elif not self.history or self.history[self.history_index] != parts:
            self.history[self.history_index + 1:] = [parts.copy()]
            self.history_index += 1
        self.previous_folder.setEnabled(self.history_index > 0)
        self.next_folder.setEnabled(self.history_index + 1 < len(self.history))
        if not MAC:
            self.folder_search.clear()
        else:
            host = self.server_title()
            self.search_action.setChecked(False)
            title = parts[-1] if parts else host
            self.folder_title.setText(title)
            self.folder_title.setToolTip(title)
            self.home.setText(self.home.fontMetrics().elidedText(host, Qt.ElideMiddle, 115))
            self.home.setToolTip(tr("Root folder · ") + host)
        self.up.setEnabled(bool(parts))
        root = self.saved["root"].rstrip("/")
        path = "/".join([root, *parts]) or "/"
        if not self.saved.get("cloud"):
            path = self.saved["host"] + "   ·   " + path
        self.location.setToolTip(path)
        self.location.setText(self.location.fontMetrics().elidedText(path, Qt.ElideMiddle, max(260, self.width()-320)))
        self.tree.clear()
        for row in sorted(rows, key=lambda r: (not r["IsDir"], r["Name"].casefold())):
            folder = row["IsDir"]
            size = "" if folder else self.locale().formattedDataSize(row["Size"])
            item = FileItem([row["Name"], size, row["ModTime"][:16].replace("T", " ")])
            item.setIcon(0, self.style().standardIcon(QStyle.SP_DirIcon if folder else QStyle.SP_FileIcon))
            item.setData(0, Qt.UserRole, folder)
            for column, value in enumerate((row["Name"].casefold(), 0 if folder else row["Size"], row["ModTime"])):
                item.setData(column, Qt.UserRole + 1, value)
            self.tree.addTopLevelItem(item)
        if MAC:
            self.tree.setFocus()
        self.status.setText(tr("Items in folder: {}").format(len(rows)))

    def activate(self, item, column):
        if item.data(0, Qt.UserRole):
            self.refresh(self.parts + [item.text(0)])
        else:
            self.download()

    def file_batch(self, message, entries, operation, *, refresh=True):
        def work():
            errors = []
            for entry in entries:
                try:
                    operation(entry)
                except Exception as exc:
                    errors.append(f"{entry}: {exc}")
            return errors

        def completed(errors):
            if errors:
                box = QMessageBox(self)
                box.setWindowTitle("Hermes Drive")
                box.setTextFormat(Qt.PlainText)
                box.setIcon(QMessageBox.Warning)
                box.setText(tr("Failed items: {} / {}").format(len(errors), len(entries)))
                box.setDetailedText("\n".join(errors))
                box.exec()
            if refresh:
                self.refresh()
            else:
                self.status.setText(tr("Downloaded files: {} / {}").format(len(entries)-len(errors), len(entries)))

        self.job(message, work, completed)

    def new_folder(self):
        if self.future or not self.drive:
            return
        drive, folder = self.drive, self.parts.copy()
        name, accepted = QInputDialog.getText(self, tr("New folder…"), tr("Name"))
        if not accepted or self.drive is not drive or self.parts != folder or self.future:
            return
        name = name.strip()
        if name in ("", ".", "..") or any(c in name for c in "/\\\0"):
            self.status.setText(tr("Invalid filename"))
            return
        if any(self.tree.topLevelItem(i).text(0) == name for i in range(self.tree.topLevelItemCount())):
            self.status.setText(tr("A file or folder with this name already exists on the server"))
            return

        def created(_):
            def show(rows):
                self.display(folder, rows)
                for item in self.tree.findItems(name, Qt.MatchExactly):
                    if item.data(0, Qt.UserRole):
                        self.tree.setCurrentItem(item)
                        self.tree.scrollToItem(item)
                        break
            self.job(tr("Loading folder…"), lambda: drive.listing(folder), show)

        self.job(tr("Creating folder…"), lambda: drive.mkdir(folder + [name]), created)

    def delete_file(self):
        files = self.selected_files()
        names = files or self.selected_folders()
        if self.future or not self.drive or not names or (files and not self.saved.get("cloud")):
            return
        drive, folder = self.drive, self.parts.copy()
        prompt = QMessageBox(self)
        prompt.setWindowTitle(tr("Delete"))
        prompt.setIcon(QMessageBox.Warning)
        prompt.setTextFormat(Qt.PlainText)
        if files:
            prompt.setText(tr("Permanently delete this file?") if len(names) == 1 else
                           tr("Permanently delete {} files?").format(len(names)))
        else:
            prompt.setText(tr("Permanently delete the selected folders and all their contents?"))
        paths = [drive.remote(folder + [name]) for name in names]
        prompt.setInformativeText(self.server_title() + "\n" + "\n".join(paths[:5]) +
                                  ("\n…" if len(paths) > 5 else ""))
        if len(paths) > 5:
            prompt.setDetailedText("\n".join(paths))
        prompt.setStandardButtons(QMessageBox.Cancel)
        remove = prompt.addButton(tr("Delete"), QMessageBox.DestructiveRole)
        prompt.setDefaultButton(QMessageBox.Cancel)
        prompt.exec()
        if prompt.clickedButton() == remove and self.drive is drive and not self.future and self.parts == folder:
            operation = drive.delete if files else drive.remove_folder
            self.file_batch(tr("Deleting…"), names, lambda name: operation(folder + [name]))

    def download(self):
        names = self.selected_files()
        if not names:
            self.status.setText(tr("Select a file to download"))
            return
        drive, folder = self.drive, self.parts.copy()
        if len(names) > 1:
            destination = QFileDialog.getExistingDirectory(self, tr("Download"))
            if not destination:
                return

            def save(name):
                if not name or name in (".", "..") or Path(name).name != name:
                    raise ValueError(tr("Invalid filename"))
                path = Path(destination) / name
                if os.path.lexists(path):
                    raise FileExistsError(tr("File already exists. Choose another name."))
                drive.transfer(folder + [name], str(path), False)

            self.file_batch(tr("Downloading…"), names, save, refresh=False)
            return
        name = names[0]
        path = QFileDialog.getSaveFileName(self, tr("Save as"), Path(name).name)[0]
        if path:
            if os.path.lexists(path):
                self.status.setText(tr("File already exists. Choose another name."))
                return
            self.job(tr("Downloading…"), lambda: drive.transfer(folder + [name], path, False),
                     lambda _: self.status.setText(tr("Saved · ") + path))

    def upload(self):
        paths = QFileDialog.getOpenFileNames(self, tr("Upload file"))[0]
        if paths:
            drive, folder = self.drive, self.parts.copy()
            self.file_batch(tr("Uploading…"), paths,
                            lambda path: drive.transfer(folder + [Path(path).name], path, True))

    def toggle_mount(self):
        if self.saved.get("cloud"):
            return
        if self.process:
            self.stop_disk(self.current)
        elif (MAC or LINUX or WINDOWS) and not self.recheck():
            return
        else:
            try:
                self.start_disk(self.current, self.saved, drive=self.drive)
            except ValueError as exc:
                self.status.setText(str(exc))

    def open_disk(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.abspath(self.target + os.sep)))

    def closeEvent(self, event):
        if self.tray and self.tray.isVisible() and QSystemTrayIcon.isSystemTrayAvailable():
            event.ignore()
            self.hide()
            if MAC:
                mac_dock.set_visible(False)
            return
        if self.future or self.mounts:
            event.ignore()
            self.status.setText(tr("Finish operations and unmount all drives before quitting"))
        else:
            self.pool.shutdown()
            event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setApplicationName("Hermes Drive")
    if LINUX:
        app.setDesktopFileName("hermes-drive")
    if WINDOWS and "--smoke-test" in sys.argv:
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            PROFILE = Path(tmp) / "test.json"
            window = Window()
            window.show()
            app.processEvents()
            if window.pages.currentIndex() != 2 or not language.catalog("ru"):
                sys.exit(1)
        sys.exit(0)
    window = Window()
    window.show()
    sys.exit(app.exec())
