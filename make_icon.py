from pathlib import Path
from PySide6.QtGui import QPainter, QImage, QColor, QLinearGradient
from PySide6.QtCore import Qt

folder = Path("build/Hermes.iconset")
folder.mkdir(exist_ok=True, parents=True)
for size in (16,32,128,256,512):
    for scale in (1,2):
        n = size * scale
        img = QImage(n,n,QImage.Format_ARGB32)
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(n/100,n/100)
        p.setPen(Qt.NoPen)
        g = QLinearGradient(20,5,70,95)
        g.setColorAt(0,QColor("#3bbefc"))
        g.setColorAt(1,QColor("#3032b0"))
        p.setBrush(g)
        p.drawRoundedRect(6,6,88,88,20,20)
        p.setBrush(Qt.white)
        for x in (28,60):
            p.drawRoundedRect(x,24,12,38,4,4)
        p.drawRect(36,38,28,10)
        p.drawRoundedRect(23,67,54,11,5,5)
        p.setBrush(QColor("#293aad"))
        p.drawEllipse(65,70,5,5)
        p.end()
        img.save(str(folder / f"icon_{size}x{size}{'@2x' if scale==2 else ''}.png"))
