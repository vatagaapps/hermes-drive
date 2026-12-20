"""macOS layout using Qt's Cocoa platform integration and system palette."""
from PySide6.QtCore import Qt, QSize
from language import tr
from PySide6.QtGui import QIcon, QKeySequence, QPalette, QFont
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel, QLineEdit,
    QComboBox, QPushButton, QFrame, QTreeWidget, QHeaderView, QToolBar,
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
    tools = QToolBar()
    tools.setMinimumHeight(41)
    tools.layout().setSpacing(6)
    tools.setIconSize(QSize(17, 17))
    tools.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
    tools.setMovable(False)
    box.addWidget(tools)

    def action(symbol, title, shortcut, callback):
        item = tools.addAction(QIcon.fromTheme(symbol), title)
        item.setShortcut(QKeySequence(shortcut))
        item.triggered.connect(lambda: callback())
        return item

    w.up = action("chevron.up", tr("Up"), "Ctrl+Up", lambda: w.refresh(w.parts[:-1]))
    action("arrow.clockwise", tr("Refresh"), "Ctrl+R", lambda: w.refresh())
    w.new_folder_btn = action("folder.badge.plus", tr("New folder…"), "Ctrl+Shift+N", w.new_folder)
    spacer = QWidget()
    spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
    tools.addWidget(spacer)
    w.download_btn = action("arrow.down.to.line", tr("Download"), "Ctrl+D", w.download)
    w.download_btn.setEnabled(False)
    action("arrow.up.to.line", tr("Upload…"), "Ctrl+U", w.upload)
    w.delete_file_btn = action("trash", tr("Delete"), "Ctrl+Backspace", w.delete_file)
    w.delete_file_btn.setEnabled(False)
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
