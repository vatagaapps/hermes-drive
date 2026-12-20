"""macOS layout using Qt's Cocoa platform integration and system palette."""
from PySide6.QtCore import Qt, QSize, QRectF
from language import tr
from PySide6.QtGui import QIcon, QKeySequence, QPalette, QFont, QColor, QAction, QPainter, QShortcut
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel, QLineEdit,
    QComboBox, QPushButton, QFrame, QTreeWidget, QHeaderView, QToolButton,
    QStyle, QSplitter, QSizePolicy,
)
from pathlib import Path
from appearance import brand


def heading(text, small=False):
    label = QLabel(text)
    font = label.font()
    font.setWeight(QFont.DemiBold)
    font.setPointSize(12 if small else 17)
    label.setFont(font)
    if small:
        label.setForegroundRole(QPalette.PlaceholderText)
    return label


def separator():
    line = QFrame()
    line.setFrameShape(QFrame.HLine)
    line.setFrameShadow(QFrame.Sunken)
    return line


def button(text, action):
    widget = QPushButton(text)
    widget.clicked.connect(lambda: action())
    return widget


def setup_form(w):
    page = QWidget()
    w.pages.addWidget(page)
    wrap = QVBoxLayout(page)
    wrap.setContentsMargins(30, 16, 30, 8)
    wrap.setSpacing(12)
    wrap.addStretch()
    title = QHBoxLayout()
    title.addWidget(brand())
    title.addSpacing(4)
    names = QVBoxLayout()
    names.setSpacing(2)
    names.addWidget(heading(tr("Connect to server")))
    names.addWidget(QLabel(tr("File access via SSH and SFTP")))
    title.addLayout(names)
    title.addStretch()
    wrap.addLayout(title)
    wrap.addWidget(separator())
    form = QFormLayout()
    form.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)
    form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
    form.setVerticalSpacing(10)
    wrap.addLayout(form)
    w.fields = {}

    def edit(name, default="", hint=""):
        field = QLineEdit(w.saved.get(name, default))
        field.setPlaceholderText(hint)
        w.fields[name] = field
        return field

    form.addRow(tr("Name"), w.server_name)
    host = QHBoxLayout()
    host.addWidget(edit("host", hint=tr("Hostname or IP address")), 1)
    host.addWidget(QLabel(tr("Port")))
    port = edit("port", "22")
    port.setFixedWidth(64)
    host.addWidget(port)
    form.addRow(tr("Server"), host)
    form.addRow(tr("Username"), edit("user", hint=tr("SSH username")))
    w.mode = QComboBox()
    w.mode.addItems([tr("Password"), tr("Private key file"), tr("SSH agent")])
    form.addRow(tr("Authentication"), w.mode)
    w.password = QLineEdit()
    w.password.setEchoMode(QLineEdit.Password)
    w.password.setPlaceholderText(tr("Not saved to disk"))
    form.addRow(tr("Password"), w.password)
    key = QHBoxLayout()
    key.addWidget(edit("key", hint="~/.ssh/id_ed25519"))
    key.addWidget(button(tr("Choose…"), w.pick_key))
    form.addRow(tr("Private key"), key)

    def auth(index):
        form.setRowVisible(w.password, index == 0)
        form.setRowVisible(key, index == 1)

    w.mode.setCurrentIndex(w.saved.get("mode", 0))
    w.mode.currentIndexChanged.connect(auth)
    auth(w.mode.currentIndex())
    form.addRow(separator())
    form.addRow(tr("Remote folder"), edit("root", "."))
    target = QHBoxLayout()
    target.addWidget(edit("target", str(Path.home() / "Hermes Drive")))
    target.addWidget(button(tr("Choose…"), w.pick_target))
    form.addRow(tr("Folder on Mac"), target)
    buttons = QHBoxLayout()
    buttons.addStretch()
    submit = button(tr("Connect"), w.connect_drive)
    submit.setDefault(True)
    for field in [*w.fields.values(), w.password]:
        field.returnPressed.connect(w.connect_drive)
    buttons.addWidget(submit)
    wrap.addLayout(buttons)
    wrap.addStretch()


# Line symbols on a 24-point grid. Paint with the current system foreground
# so icons also work without an installed Qt icon theme.
SYMBOLS = {
    "back": "M15 4 L7 12 L15 20",
    "forward": "M9 4 L17 12 L9 20",
    "up": "M4 15 L12 7 L20 15",
    "reload": "M20 11 A8 8 0 1 0 18 17 M20 4 V11 H13",
    "folder": "M13 20 H4 Q2 20 2 18 V6 Q2 4 4 4 H9 L12 7 H20 Q22 7 22 9 V12 M2 10 H22 M18 14 V22 M14 18 H22",
    "download": "M12 3 V16 M6 10 L12 16 L18 10 M3 20 H21",
    "upload": "M12 17 V3 M6 9 L12 3 L18 9 M3 20 H21",
    "delete": "M3 6 H21 M9 6 V3 H15 V6 M5 6 L6 20 Q6 21 8 21 H16 Q18 21 18 20 L19 6 M10 10 V17 M14 10 V17",
    "search": "M17 10 A7 7 0 1 1 3 10 A7 7 0 1 1 17 10 M15 15 L22 22",
}


class Capsule(QWidget):
    def __init__(self):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(3, 2, 3, 2)
        row.setSpacing(0)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        color = self.palette().color(QPalette.WindowText)
        dark = self.palette().color(QPalette.Window).lightness() < 128
        color.setAlpha(40 if dark else 14)
        p.setBrush(color)
        color.setAlpha(35 if dark else 27)
        p.setPen(color)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 18, 18)
        for i in range(1, self.layout().count()):
            x = self.layout().itemAt(i).widget().x()
            p.drawLine(x, 10, x, self.height()-11)


class SymbolButton(QToolButton):
    def __init__(self, symbol, action):
        super().__init__()
        self.setFixedSize(34 if symbol == "search" else 37, 34)
        self.setDefaultAction(action)
        self.setAutoRaise(True)
        self.setCursor(Qt.PointingHandCursor)
        self.path = SYMBOLS[symbol]
        self.tint = None
        self.svg = QSvgRenderer(self)
        action.changed.connect(self.sync_label)
        self.sync_label()

    def sync_label(self):
        action = self.defaultAction()
        self.setAccessibleName(action.text())
        self.setToolTip(action.text() + "  " + action.shortcut().toString(QKeySequence.NativeText))

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        color = self.palette().color(QPalette.Active, QPalette.WindowText)
        if self.isEnabled() and (self.underMouse() or self.isDown() or self.isChecked() or self.hasFocus()):
            fill = QColor(color)
            fill.setAlpha(52 if self.isDown() else 30)
            p.setPen(Qt.NoPen)
            p.setBrush(fill)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 2, -1, -2), 15, 15)
        if color.name() != self.tint:
            self.tint = color.name()
            self.svg.load(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{self.path}" fill="none" stroke="{self.tint}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>'.encode())
        if not self.isEnabled():
            p.setOpacity(.3)
        self.svg.render(p, QRectF((self.width()-20)/2, 7, 20, 20))


def browser_bar(w, box):
    row = QHBoxLayout()
    row.setContentsMargins(10, 8, 10, 8)
    row.setSpacing(7)
    box.addLayout(row)

    def group():
        capsule = Capsule()
        row.addWidget(capsule)
        return capsule.layout()

    def action(group, symbol, title, shortcut, callback=None):
        item = QAction(title, w.pages.widget(1))
        item.setShortcut(QKeySequence(shortcut))
        if callback:
            item.triggered.connect(lambda: callback())
        group.addWidget(SymbolButton(symbol, item))
        return item

    w.history = []
    w.history_index = -1
    navigation = group()
    w.previous_folder = action(navigation, "back", tr("Back"), "Ctrl+[", lambda: w.go_history(-1))
    w.next_folder = action(navigation, "forward", tr("Forward"), "Ctrl+]", lambda: w.go_history(1))
    w.folder_title = QLabel()
    font = w.folder_title.font()
    font.setPixelSize(16)
    font.setWeight(QFont.Bold)
    w.folder_title.setFont(font)
    w.folder_title.setTextFormat(Qt.PlainText)
    w.folder_title.setMargin(4)
    w.folder_title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    row.addWidget(w.folder_title, 1)
    w.search = QLineEdit()
    w.search.setPlaceholderText(tr("Search this folder"))
    w.search.setClearButtonEnabled(True)
    w.search.setMinimumWidth(80)
    w.search.hide()
    row.addWidget(w.search, 1)
    view = group()
    w.up = action(view, "up", tr("Up"), "Ctrl+Up", lambda: w.refresh(w.parts[:-1]))
    action(view, "reload", tr("Refresh"), "Ctrl+R", lambda: w.refresh())
    actions = group()
    w.new_folder_btn = action(actions, "folder", tr("New folder…"), "Ctrl+Shift+N", w.new_folder)
    w.download_btn = action(actions, "download", tr("Download"), "Ctrl+D", w.download)
    w.download_btn.setEnabled(False)
    action(actions, "upload", tr("Upload…"), "Ctrl+U", w.upload)
    w.delete_file_btn = action(actions, "delete", tr("Delete"), "Ctrl+Backspace", w.delete_file)
    w.delete_file_btn.setEnabled(False)
    w.search_action = action(group(), "search", tr("Search this folder"), "Ctrl+F")
    w.search_action.setCheckable(True)

    def toggle_search(visible):
        w.folder_title.setVisible(not visible)
        w.search.setVisible(visible)
        if visible:
            w.search.setFocus()
        else:
            w.search.clear()
            w.tree.setFocus()

    w.search_action.toggled.connect(toggle_search)
    w.search.textChanged.connect(w.filter_folder)
    QShortcut(QKeySequence("Esc"), w.search, activated=lambda: w.search_action.setChecked(False))


def setup_browser(w):
    split = QSplitter()
    split.setChildrenCollapsible(False)
    w.pages.addWidget(split)
    sidebar = QWidget()
    sidebar.setMinimumWidth(174)
    sidebar.setMaximumWidth(265)
    split.addWidget(sidebar)
    side = QVBoxLayout(sidebar)
    side.setContentsMargins(14, 14, 14, 10)
    side.setSpacing(8)
    side.addWidget(heading(tr("Server"), True))
    w.home = button(tr("Home folder"), lambda: w.refresh([]))
    w.home.setIcon(QIcon.fromTheme("server.rack", w.style().standardIcon(QStyle.SP_ComputerIcon)))
    w.home.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
    side.addWidget(w.home)
    w.connection.setAlignment(Qt.AlignCenter)
    side.addWidget(w.connection)
    side.addSpacing(16)
    w.finder_title = heading("Finder", True)
    side.addWidget(w.finder_title)
    w.disk_state = QLabel(tr("Drive unmounted"))
    w.disk_state.setAlignment(Qt.AlignCenter)
    side.addWidget(w.disk_state)
    w.mount_btn = button(tr("Mount"), w.toggle_mount)
    w.open_btn = button(tr("Open in Finder"), w.open_disk)
    w.open_btn.setEnabled(False)
    side.addWidget(w.mount_btn)
    side.addWidget(w.open_btn)
    side.addStretch()
    w.account = button(tr("‹  Servers"), w.disconnect_drive)
    side.addWidget(w.account)
    pane = QWidget()
    split.addWidget(pane)
    split.setStretchFactor(1, 1)
    split.setSizes([185, 640])
    box = QVBoxLayout(pane)
    box.setContentsMargins(0, 0, 0, 0)
    box.setSpacing(0)
    browser_bar(w, box)
    w.tree = QTreeWidget()
    w.tree.setSelectionMode(QTreeWidget.ExtendedSelection)
    w.tree.setContextMenuPolicy(Qt.CustomContextMenu)
    w.tree.customContextMenuRequested.connect(w.file_menu)
    w.tree.setFrameShape(QFrame.NoFrame)
    w.tree.setRootIsDecorated(False)
    w.tree.setAlternatingRowColors(True)
    w.tree.setIconSize(QSize(20, 20))
    w.tree.setHeaderLabels([tr("Name"), tr("Size"), tr("Modified")])
    w.tree.header().setStretchLastSection(False)
    w.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
    w.tree.setColumnWidth(1, 100)
    w.tree.setColumnWidth(2, 155)
    w.tree.itemDoubleClicked.connect(w.activate)
    w.tree.itemSelectionChanged.connect(w.update_download)
    box.addWidget(w.tree)
    w.location = QLabel()
    w.location.setTextFormat(Qt.PlainText)
    w.location.setMargin(8)
    w.location.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
    box.addWidget(w.location)
