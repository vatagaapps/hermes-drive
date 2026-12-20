from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPixmap
from PySide6.QtWidgets import QLabel


def label(text, role):
    widget = QLabel(text)
    widget.setObjectName(role)
    widget.setTextFormat(Qt.PlainText)
    return widget


def brand():
    image = QPixmap(72, 72)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(Qt.NoPen)
    gradient = QLinearGradient(0, 0, 46, 72)
    gradient.setColorAt(0, QColor("#38bdf8"))
    gradient.setColorAt(1, QColor("#303bc7"))
    painter.setBrush(gradient)
    painter.drawRoundedRect(0, 0, 72, 72, 17, 17)
    painter.setBrush(Qt.white)
    for x in (18, 44):
        painter.drawRoundedRect(x, 14, 10, 32, 3, 3)
    painter.drawRect(26, 25, 20, 8)
    painter.drawRoundedRect(14, 50, 44, 9, 4, 4)
    painter.setBrush(QColor("#303bc7"))
    painter.drawEllipse(49, 52, 5, 5)
    painter.end()
    image.setDevicePixelRatio(2)
    logo = QLabel()
    logo.setPixmap(image)
    return logo


def theme(dark):
    if dark:
        bg, surface, line, text, muted, hover = "#191b21","#242730","#3c414d","#f1f4fc","#abb5c7","#323949"
        accent, selected, green = "#83afff","#263959","#60dbad"
    else:
        bg, surface, line, text, muted, hover = "#f5f7fb","#ffffff","#d9dfe9","#17243c","#5c6a80","#edf2fb"
        accent, selected, green = "#255bd5","#e4eeff","#087553"
    return f"""
        QWidget#window {{ background: {bg}; }}
        QLabel, QLineEdit, QComboBox, QPushButton, QTreeWidget {{
            color: {text}; font-size: 13px;
        }}
        QLabel#brand {{ font-size: 17px; font-weight: 700; }}
        QLabel#title {{ font-size: 24px; font-weight: 700; }}
        QLabel#section {{ font-size: 15px; font-weight: 600; }}
        QLabel#caption {{ font-weight: 500; }}
        QLabel#quiet, QLabel#offline {{ color: {muted}; }}
        QLabel#online {{ color: {green}; font-weight: 600; }}
        QFrame#panel, QTreeWidget {{ background: {surface}; border: 1px solid {line}; border-radius: 12px; }}
        QLineEdit, QComboBox, QPushButton {{
            background: {surface}; border: 1px solid {line}; border-radius: 7px;
            padding: 0 11px; min-height: 34px;
        }}
        QComboBox::drop-down {{ border: none; width: 28px; }}
        QLineEdit:focus, QComboBox:focus, QPushButton:focus {{ border-color: {accent}; }}
        QPushButton:hover, QPushButton:pressed {{ background: {hover}; }}
        QPushButton#primary {{ background: #275ee0; border-color: #275ee0; color: white; font-weight: 600; }}
        QPushButton#primary:hover {{ background: #194dc6; }}
        QPushButton:disabled, QPushButton#primary:disabled {{ color: {muted}; background: {bg}; border-color: {line}; }}
        QTreeWidget {{ padding: 6px; outline: none; }}
        QTreeWidget::item {{ height: 36px; padding-left: 5px; }}
        QTreeWidget::item:hover {{ background: {hover}; }}
        QTreeWidget::item:selected {{ background: {selected}; color: {accent}; }}
        QHeaderView::section {{ background: {surface}; color: {muted}; text-align: left;
            padding: 8px; border: none; border-bottom: 1px solid {line}; font-weight: 500; }}
    """
