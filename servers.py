from language import LANGUAGES, tr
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
from drive import Drive, linux_mount_available, fuse_t_available, unmount
from profiles import AGENT, LINUX, key_locked, login_item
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
        top.addWidget(QLabel(tr("<h3>Hermes Agent Servers</h3>")))
        top.addStretch()
        top.addWidget(btn(tr("Settings…"), self.preferences))
        box.addLayout(top)
        self.servers = QTreeWidget()
        self.servers.setRootIsDecorated(False)
        self.servers.setAlternatingRowColors(True)
        self.servers.setStyleSheet("QTreeWidget::item { min-height: 30px; }")
        self.servers.setHeaderLabels([tr("Server"), tr("Folder"), tr("Favorites"), tr("Drive")])
        self.servers.header().setStretchLastSection(False)
        self.servers.header().setSectionResizeMode(0, QHeaderView.Stretch)
        for i, width in enumerate((145, 96, 125), 1):
            self.servers.setColumnWidth(i, width)
        self.servers.itemSelectionChanged.connect(self.selection)
        self.servers.itemClicked.connect(self.favorite_changed)
        self.servers.itemDoubleClicked.connect(lambda item, col: self.visit() if col != 2 else None)
        box.addWidget(self.servers, 1)
        self.empty = QLabel(tr("Add your first server."))
        self.empty.setAlignment(Qt.AlignCenter)
        box.addWidget(self.empty, 1)
        bar = QHBoxLayout()
        box.addLayout(bar)
        bar.addWidget(btn(tr("Add…"), self.choose_protocol))
        self.edit_btn = btn(tr("Edit…"), self.edit)
        self.delete_btn = btn(tr("Delete"), self.remove)
        self.default_btn = btn(tr("Default"), self.set_default)
        for b in (self.edit_btn, self.delete_btn, self.default_btn):
            bar.addWidget(b)
        bar.addStretch()
        self.browse_btn = btn(tr("Connect"), self.visit)
        self.browse_btn.setDefault(True)
        self.volume_btn = btn(tr("Mount"), self.volume)
        bar.addWidget(self.volume_btn)
        bar.addWidget(self.browse_btn)
        self.back = btn(tr("‹  Servers"), self.show_servers)
        self.pages.widget(0).layout().insertWidget(0, self.back, 0, Qt.AlignLeft)
        if sys.platform != "darwin":
            self.pages.widget(0).layout().insertWidget(1, self.server_name)
        self.menu_bar = QMenuBar(self)
        layout.setMenuBar(self.menu_bar)
        menu = self.menu_bar.addMenu("Hermes Drive")
        menu.addAction(tr("Hermes Agent Servers"), self.show_servers).setShortcut(QKeySequence("Ctrl+1"))
        menu.addAction(tr("Close Window"), self.close).setShortcut(QKeySequence.Close)
        prefs = menu.addAction(tr("Settings…"), self.preferences)
        prefs.setMenuRole(QAction.PreferencesRole)
        prefs.setShortcut(QKeySequence("Ctrl+,"))
        menu.addAction(tr("Mount favorites"), self.mount_favorites)
        quit_action = menu.addAction(tr("Quit Hermes Drive"), self.quit_app)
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
        cloud = self.store.servers.get(key, {}).get("cloud")
        self.volume_btn.setEnabled(bool(key and not cloud))
        self.volume_btn.setText(tr("Unmount") if mounted else tr("Mount"))
        if self.pages.currentIndex() == 2 and key and not self.future:
            p = self.store.servers[key]
            self.status.setText(self.errors.get(key) or (p["name"] if cloud else p["user"] + "@" + p["host"] + "  →  " + p["target"]))

    def reload_servers(self, key=None):
        key = key or self.selected() or self.store.default
        self.servers.blockSignals(True)
        self.servers.clear()
        for uid, p in self.store.servers.items():
            name = p["name"] or p["host"]
            if uid == self.store.default:
                name += "  ·  " + tr("Default")
            state = "Hermes Agent" if p.get("direct") else "Nous Portal" if p.get("cloud") else tr("Unmounted")
            if uid in self.mounts:
                state = tr("Mounted") if self.mounts[uid]["ready"] else tr("Connecting…")
            elif uid in self.errors:
                state = tr("Error")
            item = QTreeWidgetItem([name, p["root"], "", state])
            item.setToolTip(0, p["name"] if p.get("cloud") else p["user"] + "@" + p["host"])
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

    def portal_login(self):
        if self.future:
            return
        import portal_auth

        def focus():
            self.show_window()
            if sys.platform != "darwin":
                return
            import mac_dock
            mac_dock.message(None, mac_dock.c_bool)(
                mac_dock.application(), mac_dock.selector(b"activateIgnoringOtherApps:"), True)

        def failed(exc):
            focus()
            self.status.setText("Nous Portal · " + str(exc))

        def authorized(token):
            focus()
            title = tr("Signed in to Nous Portal")

            def display_agents(agents):
                self.status.setText(title)
                dialog = QDialog(self)
                dialog.setWindowTitle(title)
                layout = QVBoxLayout(dialog)
                choices = QComboBox()
                for name, url in agents:
                    choices.addItem(name, url)
                if agents:
                    layout.addWidget(choices)
                host = QLineEdit()
                host.setPlaceholderText("… .agents.nousresearch.com")
                layout.addWidget(host)
                files = QPushButton(tr("Open files"))
                files.setDefault(True)
                files.clicked.connect(dialog.accept)
                layout.addWidget(files)

                def update_choice():
                    origin = portal_auth.agent_origin(choices.currentData() or "")
                    host.setText(origin)
                    host.setReadOnly(bool(origin))

                def validate():
                    files.setEnabled(bool(portal_auth.agent_origin(host.text().strip())))

                host.textChanged.connect(validate)
                choices.currentIndexChanged.connect(update_choice)
                update_choice()
                validate()
                if dialog.exec() == QDialog.Accepted:
                    origin = portal_auth.agent_origin(host.text().strip())
                    if origin:
                        self.open_cloud(origin, choices.currentText() or origin.split("//")[1].split(".")[0])

            self.job(title, lambda: portal_auth.list_agents(token), display_agents,
                     lambda exc: self.status.setText(title + " · " + tr("Could not load agents")))

        self.job(tr("Continue in your browser…"), portal_auth.sign_in, authorized, failed)

    def open_cloud(self, origin, name, key=None, user=None):
        if self.future or self.pages.currentIndex() != 2:
            return
        from cloud import Cloud, Dashboard, dashboard_origin
        title = "Hermes Agent" if user else "Nous Portal"
        try:
            if user:
                origin = dashboard_origin(origin)
                if origin.startswith("http://"):
                    warning = ("HTTP передаёт пароль и файлы без шифрования. Продолжить?"
                               if self.store.language == "ru" else
                               "HTTP sends passwords and files without encryption. Continue?")
                    if QMessageBox.question(self, origin, warning, QMessageBox.Yes | QMessageBox.No,
                                            QMessageBox.No) != QMessageBox.Yes:
                        return
                password, ok = QInputDialog.getText(self, origin, tr("Password"), QLineEdit.Password)
                if not ok:
                    return
                session = Dashboard(origin, user, password)
            else:
                session = Cloud(origin, restore=bool(key))
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, title, str(exc))
            return

        def connected(rows):
            existing = key or next((uid for uid, profile in self.store.servers.items()
                                    if profile.get("cloud") and profile["host"] == origin
                                    and bool(profile.get("direct")) == bool(user)
                                    and (not user or profile["user"] == user)), None)
            profile = dict(name=name, host=origin, root=session.root, cloud=True)
            if user:
                profile.update(direct=True, user=user)
            self.current = self.store.put(existing, profile)
            self.saved = self.store.servers[self.current]
            self.show_window()
            self.drive = session
            if session.storage_error:
                QMessageBox.warning(self, title, str(session.storage_error))
            self.pages.setCurrentIndex(1)
            self.sync_disk()
            self.display([], rows)

        def failed(exc):
            self.show_window()
            QMessageBox.warning(self, title, str(exc))

        self.job(tr("Connecting…") if key or user else tr("Continue in your browser…"), session.connect, connected, failed)

    def show_servers(self):
        if self.future:
            return
        self.password.clear()
        self.set_connected(False)
        if self.drive and self.saved.get("cloud"):
            self.drive.close()
        self.drive = None
        if hasattr(self, "history"):
            self.history.clear()
            self.history_index = -1
            if hasattr(self, "search_action"):
                self.search_action.setChecked(False)
            else:
                self.folder_search.clear()
        self.tree.clear()
        self.pages.setCurrentIndex(2)
        self.status.setText(tr("Select a server or add a new one."))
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
        if key and key not in self.mounts and QMessageBox.question(self, tr("Delete server?"),
                tr("Only the local profile will be deleted."), QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            profile = self.store.servers[key]
            if profile.get("cloud") and not profile.get("direct"):
                from session_store import session
                try:
                    session(profile["host"], remove=True)
                except OSError as exc:
                    QMessageBox.warning(self, "Nous Portal", str(exc))
                    return
            self.store.remove(key)
            self.show_servers()

    def choose_protocol(self):
        options = ["Hermes Agent (Self-Hosted)", "SSH"]
        if LINUX or sys.platform in ("darwin", "win32"):
            options.insert(0, "Nous Portal")
        protocol, ok = QInputDialog.getItem(self, tr("Add…"), tr("Protocol"), options, 0, False)
        if not ok:
            return
        if protocol == "Nous Portal":
            self.portal_login()
        elif protocol == "SSH":
            self.edit_new()
        else:
            host, ok = QInputDialog.getText(self, "Hermes Agent", "URL", text="http://127.0.0.1:9120")
            if not ok:
                return
            user, ok = QInputDialog.getText(self, "Hermes Agent", tr("Username"))
            if ok and user.strip():
                self.open_cloud(host.strip(), user.strip() + " @ " + host.strip(), user=user.strip())

    def edit_new(self):
        self.prepare(None)

    def edit(self):
        key = self.selected()
        profile = self.store.servers[key]
        if profile.get("cloud"):
            name, ok = QInputDialog.getText(self, tr("Edit…"), tr("Name"), text=profile["name"])
            if ok and name.strip():
                profile["name"] = name.strip()
                self.store.save()
                self.reload_servers(key)
            return
        self.prepare(key)

    def prepare(self, key):
        self.current = key
        self.saved = p = self.store.servers.get(key, {})
        self.server_name.setText(p.get("name", ""))
        target = str(Path.home() / "Hermes Drive")
        if os.name == "nt":
            from win_drive import free_letter
            target = free_letter(self.store.servers.values())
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
        self.status.setText(tr("The profile will be saved on successful sign-in."))
        self.fields["host"].setFocus()

    def visit(self):
        key = self.selected()
        if not key or self.future:
            return
        profile = self.store.servers[key]
        if profile.get("cloud"):
            self.open_cloud(profile["host"], profile["name"], key, profile["user"] if profile.get("direct") else None)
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
        dlg.setWindowTitle(tr("Hermes Drive Settings"))
        form = QFormLayout(dlg)
        form.setVerticalSpacing(14)
        lang = QComboBox()
        for code, title in LANGUAGES.items():
            lang.addItem(title, code)
        lang.setCurrentIndex(lang.findData(self.store.language))
        form.addRow(tr("Language"), lang)
        manage = btn(tr("Manage servers…"), lambda: (dlg.reject(), self.show_servers()))
        form.addRow(tr("Hermes Agent Servers"), manage)
        login = QCheckBox(tr("Open Hermes Drive at login") if LINUX else tr("Open Hermes Drive when I log in to macOS"))
        login.setChecked(AGENT.exists())
        if LINUX or sys.platform == "darwin":
            form.addRow(login)
        default = QCheckBox(tr("Mount the default server"))
        favorites = QCheckBox(tr("Mount favorite volumes"))
        default.setChecked(self.store.auto)
        favorites.setChecked(self.store.favorites)
        form.addRow(tr("On startup"), default)
        form.addRow("", favorites)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText(tr("Save"))
        buttons.button(QDialogButtonBox.Cancel).setText(tr("Cancel"))
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        form.addRow(buttons)
        if dlg.exec():
            try:
                if (LINUX or sys.platform == "darwin") and login.isChecked() != AGENT.exists():
                    login_item(login.isChecked())
                self.store.language = lang.currentData()
                self.store.auto = default.isChecked()
                self.store.favorites = favorites.isChecked()
                self.store.save()
                self.apply_language()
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
        self.pending = [k for k in keys if k in self.store.servers and k not in self.mounts
                        and not self.store.servers[k].get("cloud")]
        if not self.pending:
            self.status.setText(tr("No additional volumes to mount."))
        self.next_volume()

    def next_volume(self):
        if self.future or not self.pending:
            return
        if not (linux_mount_available() if LINUX else fuse_t_available()):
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
        title = tr("Password") if p["mode"] == 0 else tr("Key passphrase")
        value, ok = QInputDialog.getText(self, title, p["user"] + "@" + p["host"], QLineEdit.Password)
        return value if ok else None

    def start_disk(self, key, p, secret="", drive=None):
        target = p["target"]
        for info in self.mounts.values():
            a, b = (Path(t).absolute() for t in (target, info["target"]))
            if a == b or a in b.parents or b in a.parents:
                raise ValueError(tr("Choose a separate folder for each drive."))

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

        self.job(tr("Mounting…"), mount, started, lambda exc: self.mount_error(key, exc))

    def mount_error(self, key, exc):
        self.errors[key] = str(exc)
        self.reload_servers(key)
        self.status.setText(str(exc))
        QTimer.singleShot(0, self.next_volume)

    def stop_disk(self, key):
        info = self.mounts[key]
        if QMessageBox.question(self, tr("Unmount"), tr("Have you closed all files and finished writing?"),
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            self.job(tr("Unmounting…"), lambda: unmount(info["process"], info["target"]), lambda _: None)

    def sync_disk(self):
        info = self.mounts.get(self.current)
        self.process = info["process"] if info else None
        self.target = info["target"] if info else ""
        cloud = bool(self.drive and self.saved.get("cloud"))
        if hasattr(self, "finder_title"):
            self.finder_title.setVisible(not cloud)
            self.connection.setVisible(not cloud)
            self.delete_file_btn.setVisible(True)
        for widget in (self.mount_btn, self.open_btn, self.disk_state):
            widget.setVisible(not cloud)
        self.mount_btn.setText(tr("Unmount") if info else tr("Mount"))
        self.open_btn.setEnabled(bool(info and info["ready"]))
        self.disk_state.setText((tr("Drive mounted") if info["ready"] else tr("Connecting…")) if info else tr("Drive unmounted"))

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
                self.status.setText(self.errors.get(key, tr("Drive unmounted")))
            elif not info["ready"] and (os.path.isdir if os.name == "nt" else os.path.ismount)(info["target"] + os.sep):
                info["ready"] = True
                self.sync_disk()
                self.reload_servers()
                if self.current == key:
                    self.status.setText(tr("Drive mounted") + " · " + info["target"])
                if info["reveal"] and sys.platform == "darwin":
                    QDesktopServices.openUrl(QUrl.fromLocalFile(info["target"]))
