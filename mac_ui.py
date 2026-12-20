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
    names.addWidget(heading(tr("Подключение к серверу")))
    names.addWidget(QLabel(tr("Доступ к файлам по SSH и SFTP")))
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

    form.addRow(tr("Название"), w.server_name)
    host = QHBoxLayout()
    host.addWidget(edit("host", hint=tr("Имя хоста или IP-адрес")), 1)
    host.addWidget(QLabel(tr("Порт")))
    port = edit("port", "22")
    port.setFixedWidth(64)
    host.addWidget(port)
    form.addRow(tr("Сервер"), host)
    form.addRow(tr("Пользователь"), edit("user", hint=tr("Имя для входа по SSH")))
    w.mode = QComboBox()
    w.mode.addItems([tr("Пароль"), tr("Закрытый ключ из файла"), tr("SSH-агент")])
    form.addRow(tr("Способ входа"), w.mode)
    w.password = QLineEdit()
    w.password.setEchoMode(QLineEdit.Password)
    w.password.setPlaceholderText(tr("Не сохраняется на диске"))
    form.addRow(tr("Пароль"), w.password)
    key = QHBoxLayout()
    key.addWidget(edit("key", hint="~/.ssh/id_ed25519"))
    key.addWidget(button(tr("Выбрать…"), w.pick_key))
    form.addRow(tr("Закрытый ключ"), key)

    def auth(index):
        form.setRowVisible(w.password, index == 0)
        form.setRowVisible(key, index == 1)

    w.mode.setCurrentIndex(w.saved.get("mode", 0))
    w.mode.currentIndexChanged.connect(auth)
    auth(w.mode.currentIndex())
    form.addRow(separator())
    form.addRow(tr("Папка на сервере"), edit("root", "."))
    target = QHBoxLayout()
    target.addWidget(edit("target", str(Path.home() / "Hermes Drive")))
    target.addWidget(button(tr("Выбрать…"), w.pick_target))
    form.addRow(tr("Папка на Mac"), target)
    buttons = QHBoxLayout()
    buttons.addStretch()
    submit = button(tr("Подключиться"), w.connect_drive)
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
    side.addWidget(heading(tr("Сервер"), True))
    w.home = button(tr("Домашняя папка"), lambda: w.refresh([]))
    w.home.setIcon(QIcon.fromTheme("server.rack", w.style().standardIcon(QStyle.SP_ComputerIcon)))
    w.home.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
    side.addWidget(w.home)
    w.connection.setAlignment(Qt.AlignCenter)
    side.addWidget(w.connection)
    side.addSpacing(16)
    side.addWidget(heading("Finder", True))
    w.disk_state = QLabel(tr("Диск отключён"))
    w.disk_state.setAlignment(Qt.AlignCenter)
    side.addWidget(w.disk_state)
    w.mount_btn = button(tr("Монтировать"), w.toggle_mount)
    w.open_btn = button(tr("Открыть в Finder"), w.open_disk)
    w.open_btn.setEnabled(False)
    side.addWidget(w.mount_btn)
    side.addWidget(w.open_btn)
    side.addStretch()
    w.account = button(tr("‹  Серверы"), w.disconnect_drive)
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

    w.up = action("chevron.up", tr("Выше"), "Ctrl+Up", lambda: w.refresh(w.parts[:-1]))
    action("arrow.clockwise", tr("Обновить"), "Ctrl+R", lambda: w.refresh())
    spacer = QWidget()
    spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
    tools.addWidget(spacer)
    w.download_btn = action("arrow.down.to.line", tr("Скачать"), "Ctrl+D", w.download)
    w.download_btn.setEnabled(False)
    action("arrow.up.to.line", tr("Загрузить…"), "Ctrl+U", w.upload)
    w.tree = QTreeWidget()
    w.tree.setFrameShape(QFrame.NoFrame)
    w.tree.setRootIsDecorated(False)
    w.tree.setAlternatingRowColors(True)
    w.tree.setIconSize(QSize(20, 20))
    w.tree.setHeaderLabels([tr("Имя"), tr("Размер"), tr("Изменено")])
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
