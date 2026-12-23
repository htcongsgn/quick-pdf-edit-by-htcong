"""Image placement preview for Quick PDF Edit by HTCONG. AGPL-3.0-only."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QBuffer, QByteArray, QIODevice, QRectF, Signal, QTimer, QSignalBlocker
from PySide6.QtGui import QColor, QImage, QImageReader, QPainter, QPen, QPixmap, QTransform
from PySide6.QtWidgets import (
    QDialog, QDoubleSpinBox, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QVBoxLayout, QWidget,
)

from pdf_engine import ImageOperation, PdfEngine

MM = 25.4 / 72
FILTER = "Images (*.png *.jpg *.jpeg *.bmp *.webp)"


def load_image(filename: str) -> QImage:
    reader = QImageReader(filename)
    reader.setAutoTransform(True)  # respect camera orientation
    if bytes(reader.format()).lower() not in (b'png', b'jpg', b'jpeg', b'bmp', b'webp'):
        raise ValueError("Choose a PNG, JPG, BMP or WebP image.")
    size = reader.size()
    if size.width() * size.height() > 40_000_000:
        raise ValueError("This image is too large. Resize it to 40 megapixels or less.")
    image = reader.read()
    if image.isNull():
        raise ValueError("Cannot open this image. " + reader.errorString())
    image.setDevicePixelRatio(1)
    return image


def image_bytes(image: QImage, photo: bool) -> bytes:
    # Embed just the rendered pixels, independent of the source path and EXIF.
    pixels = QImage(image.size(), QImage.Format.Format_RGBA8888 if image.hasAlphaChannel()
                    else QImage.Format.Format_RGB888)
    if pixels.isNull():
        raise MemoryError("Not enough memory to prepare this image.")
    painter = QPainter(pixels)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
    painter.drawImage(0, 0, image)
    painter.end()
    data = QByteArray()
    buf = QBuffer(data)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    jpeg = photo and not pixels.hasAlphaChannel()
    if not pixels.save(buf, 'JPEG' if jpeg else 'PNG', 96 if jpeg else -1):
        raise ValueError("Cannot encode this image.")
    buf.close()
    return bytes(data)


class PlacementCanvas(QWidget):
    """Store the frame in displayed PDF points. Only painting uses zoomed pixels."""
    changed = Signal()

    def __init__(self, image, width, height):
        super().__init__()
        self.image = image
        self.pw, self.ph = width, height
        self.zoom = 1.0
        self.background = QPixmap()
        self.drag = None
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.reset()

    @property
    def ratio(self):
        return self.image.height() / self.image.width()

    @property
    def max_width(self):
        return min(self.pw, self.ph / self.ratio)

    @property
    def min_width(self):
        return min(6.0, self.max_width)

    def place(self, x, y, width):
        width = min(self.max_width, max(self.min_width, width))
        height = width * self.ratio
        x = max(0., min(x, self.pw - width))
        y = max(0., min(y, self.ph - height))
        self.frame = QRectF(x, y, width, height)
        self.changed.emit()
        self.update()

    def reset(self):
        w = min(self.pw * .32, self.ph * .30 / self.ratio, 180.)
        self.place((self.pw-w)/2, (self.ph-w*self.ratio)/2, w)

    def rotate(self):
        center = self.frame.center()
        self.image = self.image.transformed(QTransform().rotate(90))
        w = min(self.frame.height(), self.max_width)
        self.place(center.x()-w/2, center.y()-w*self.ratio/2, w)

    def screen_frame(self):
        r = self.frame
        return QRectF(r.topLeft()*self.zoom, r.bottomRight()*self.zoom)

    def corners(self):
        r = self.screen_frame()
        return [r.topLeft(), r.topRight(), r.bottomRight(), r.bottomLeft()]

    def paintEvent(self, event):
        p = QPainter(self)
        p.drawPixmap(0, 0, self.background)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        r = self.screen_frame()
        p.drawImage(r, self.image)
        p.setPen(QPen(QColor("#ffffff"), 3))
        p.drawRect(r)
        p.setPen(QPen(QColor("#1265cc"), 1.5))
        p.drawRect(r)
        p.setBrush(QColor("#ffffff"))
        for pt in self.corners():
            p.drawEllipse(pt, 4.5, 4.5)
        p.end()

    def hit(self, pos):
        points = self.corners()
        i = min(range(4), key=lambda n: (points[n]-pos).manhattanLength())
        if (points[i]-pos).manhattanLength() <= 12:
            return i
        return -1 if self.screen_frame().contains(pos) else None

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        self.setFocus()
        pos = event.position()
        idx = self.hit(pos)
        point = pos / self.zoom
        if idx is None:
            # Click an empty area to move the centre there.
            self.place(point.x()-self.frame.width()/2, point.y()-self.frame.height()/2,
                       self.frame.width())
            idx = -1
        self.drag = idx, point, QRectF(self.frame)
        if idx == -1:
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        pos = event.position()
        if self.drag is None:
            idx = self.hit(pos)
            if idx is None:
                self.setCursor(Qt.CursorShape.CrossCursor)
            elif idx == -1:
                self.setCursor(Qt.CursorShape.OpenHandCursor)
            else:
                self.setCursor(Qt.CursorShape.SizeFDiagCursor if idx%2 == 0
                               else Qt.CursorShape.SizeBDiagCursor)
            return
        idx, start, r = self.drag
        delta = pos / self.zoom - start
        if idx == -1:
            self.place(r.x()+delta.x(), r.y()+delta.y(), r.width())
            return
        # Project the pointer onto the diagonal, fixing the opposite corner.
        sx = -1 if idx in (0, 3) else 1
        sy = -1 if idx in (0, 1) else 1
        ax = r.right() if sx < 0 else r.left()
        ay = r.bottom() if sy < 0 else r.top()
        k = self.ratio
        change = (sx*delta.x()+k*sy*delta.y())/(1+k*k)
        limit = min(ax if sx < 0 else self.pw-ax, (ay if sy < 0 else self.ph-ay)/k)
        w = min(limit, max(self.min_width, r.width()+change))
        self.place(ax-w if sx < 0 else ax, ay-w*k if sy < 0 else ay, w)

    def mouseReleaseEvent(self, event):
        self.drag = None
        self.unsetCursor()

    def keyPressEvent(self, event):
        direction = {Qt.Key.Key_Left: (-1,0), Qt.Key.Key_Right: (1,0),
                     Qt.Key.Key_Up: (0,-1), Qt.Key.Key_Down: (0,1)}.get(event.key())
        if direction is None:
            return super().keyPressEvent(event)
        step = 5 if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else .5
        self.place(self.frame.x()+step*direction[0], self.frame.y()+step*direction[1],
                   self.frame.width())


class InsertImageDialog(QDialog):
    def __init__(self, engine: PdfEngine, page_index: int, filename: str, parent=None):
        super().__init__(parent)
        self.engine, self.page_index = engine, page_index
        self.setWindowTitle("Insert Image  •  Quick PDF Edit by HTCONG")
        self.photo = Path(filename).suffix.lower() in ('.jpg', '.jpeg')
        _, _, w, h = engine.page_bounds(page_index)
        self.canvas = PlacementCanvas(load_image(filename), w, h)
        self.fit_mode = True
        self.setMinimumSize(660, 450)
        screen = self.screen().availableGeometry()
        self.resize(min(1100, int(screen.width()*.91)), min(860, int(screen.height()*.89)))
        self.setStyleSheet("""
            QDialog { background: #f8fafc; }
            QLabel { color: #334155; }
            QPushButton, QDoubleSpinBox { color: #18304c; background: white;
                border: 1px solid #cbd5e1; border-radius: 6px; padding: 6px 10px; }
            QPushButton:hover { background: #e5efff; border-color: #9abbf2; }
            QPushButton:disabled { color: #94a3b8; }
            QPushButton#apply { background: #125cc4; color: white; font-weight: bold;
                padding: 9px 20px; border: none; }
            QPushButton#apply:hover { background: #0b499e; }
        """)
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)
        top = QHBoxLayout()
        root.addLayout(top)
        name = QLabel(f"Insert Image   ·   Page {page_index+1} / {engine.page_count}")
        name.setStyleSheet("font-size: 17px; font-weight: bold; color: #112d4e")
        top.addWidget(name)
        top.addStretch()

        def button(row, label, action):
            b = QPushButton(label)
            b.setAutoDefault(False)
            b.clicked.connect(action)
            row.addWidget(b)
            return b

        self.minus = button(top, "−", lambda: self.scale(.8))
        self.percent = QLabel()
        self.percent.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.percent.setMinimumWidth(52)
        top.addWidget(self.percent)
        self.plus = button(top, "+", lambda: self.scale(1.25))
        button(top, "Fit page", self.fit)
        self.scroll = QScrollArea()
        self.scroll.setWidget(self.canvas)
        self.scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.scroll.setStyleSheet("QScrollArea {background:#dbe3ed; border:1px solid #cbd5e1;}")
        root.addWidget(self.scroll, 1)
        hint = QLabel("Drag to move or click to place. Drag a corner to resize. "
                      "Use arrow keys for precise placement.")
        hint.setWordWrap(True)
        root.addWidget(hint)
        controls = QHBoxLayout()
        root.addLayout(controls)
        controls.addWidget(QLabel("Width"))
        self.width_mm = QDoubleSpinBox()
        self.width_mm.setDecimals(2)
        self.width_mm.setSingleStep(1)
        self.width_mm.setSuffix(" mm")
        self.width_mm.setKeyboardTracking(False)
        self.width_mm.valueChanged.connect(self.set_width)
        controls.addWidget(self.width_mm)
        self.height_label = QLabel()
        controls.addWidget(self.height_label)
        button(controls, "Rotate 90°", self.rotate)
        button(controls, "Reset", self.reset)
        controls.addStretch()
        button(controls, "Cancel", self.reject)
        self.apply_button = button(controls, "Insert Image", self.accept)
        self.apply_button.setObjectName("apply")
        self.canvas.changed.connect(self.sync)
        self.sync()
        self.canvas.setFocus()
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.fit)
        self.layout().activate()
        self.fit()

    def sync(self):
        c = self.canvas
        with QSignalBlocker(self.width_mm):
            self.width_mm.setRange(c.min_width*MM, c.max_width*MM)
            self.width_mm.setValue(c.frame.width()*MM)
        self.height_label.setText(f"×  {c.frame.height()*MM:.2f} mm   ")

    def set_width(self, mm):
        c = self.canvas
        c.place(c.frame.x(), c.frame.y(), mm/MM)
        self.reveal()

    def reset(self):
        self.canvas.reset()
        self.reveal()

    def rotate(self):
        self.canvas.rotate()
        self.reveal()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.fit_mode:
            self.timer.start(40)

    def fit(self):
        self.fit_mode = True
        area = self.scroll.maximumViewportSize()
        c = self.canvas
        self.render(min((area.width()-16)/c.pw, (area.height()-16)/c.ph))

    def scale(self, factor):
        self.timer.stop()
        self.fit_mode = False
        self.render(self.canvas.zoom*factor)
        self.reveal()

    def reveal(self):
        pos = self.canvas.screen_frame().center()
        self.scroll.ensureVisible(round(pos.x()), round(pos.y()), 110, 100)
        self.canvas.setFocus()

    def render(self, scale):
        c = self.canvas
        limit = min(6., (14_000_000/(c.pw*c.ph))**.5, 14000/max(c.pw,c.ph))
        floor = min(limit, .25, 180/max(c.pw,c.ph))
        scale = min(limit, max(floor, scale))
        pix = self.engine.render_page(self.page_index, scale)
        image = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888).copy()
        c.zoom = scale
        c.background = QPixmap.fromImage(image)
        c.setFixedSize(c.background.size())
        c.update()
        self.percent.setText(f"{scale:.0%}")
        self.minus.setEnabled(scale > floor)
        self.plus.setEnabled(scale < limit)

    def operation(self):
        r = self.canvas.frame
        return ImageOperation(self.page_index, (r.left(), r.top(), r.right(), r.bottom()),
                              image_bytes(self.canvas.image, self.photo))
