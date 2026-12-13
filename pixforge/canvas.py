"""Senkron karşılaştırma, boyama ve piksel inceleme tuvali."""

from PySide6.QtCore import Qt, Signal, QRectF, QPointF
from PySide6.QtGui import QImage, QPainter, QColor, QPen, QPixmap, QBrush, QPainterPath, QPolygonF
from PySide6.QtWidgets import QWidget, QVBoxLayout
from .design import INK, tr, label, button


def qimage(im):
    raw = im.tobytes()
    image = QImage(raw, im.width, im.height, im.width * 4, QImage.Format_RGBA8888)
    image._pixels = raw
    return image


class Histogram(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(74)
        self.series = []

    def image(self, im):
        self.series = []
        if im:
            rgb = im.histogram()
            for i in range(3):
                v = rgb[i * 256 : i * 256 + 256]
                self.series.append([(x / max(v)) ** 0.42 for x in v])
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor(INK["bg"]))
        p.setPen(QColor(INK["field"]))
        for i in range(1, 4):
            p.drawLine(w * i // 4, 0, w * i // 4, h)
        for color, data in zip(("#fb6e71", "#54d9ac", "#5c98ff"), self.series):
            line = QPainterPath(QPointF(0, h))
            for x, a in enumerate(data):
                line.lineTo(w * x / 255, h - a * (h - 4))
            line.lineTo(w, h)
            p.fillPath(line, QColor("#53" + color[1:]))
            p.setPen(QPen(QColor(color), 1))
            p.drawPath(line)
        p.end()


class Canvas(QWidget):
    zoomed = Signal(str)
    inspected = Signal(str)
    painted = Signal()
    openFiles = Signal()

    def __init__(self):
        super().__init__()
        self.setMouseTracking(True)
        self.setMinimumSize(240, 175)
        self.before = self.after = None
        self.ratio = 0.5
        self.mode = "after"
        self.factor = 1
        self.pan = QPointF()
        self.drag = ""
        self.cursor_at = None
        self.pinned = False
        self.overlay = True
        self.brush = 0
        self.shape = "brush"
        self.show_mask = True
        self.erase = False
        self.strokes = []
        self.undone = []
        self.checker = QPixmap(20, 20)
        self.checker.fill(QColor("#94989e"))
        p = QPainter(self.checker)
        for x in (0, 10):
            p.fillRect(x, x, 10, 10, QColor("#bfc3c7"))
        p.end()
        self.empty = QWidget(self)
        l = QVBoxLayout(self.empty)
        l.setSpacing(9)
        l.setAlignment(Qt.AlignCenter)
        l.addSpacing(104)
        head = label("Bir görsel bırak|Drop an image", "brand")
        head.setAlignment(Qt.AlignCenter)
        l.addWidget(head)
        sub = label(
            "Birden çok dosya veya klasör de ekleyebilirsin.|Add multiple files or a folder.", "muted", True
        )
        sub.setMinimumWidth(260)
        sub.setAlignment(Qt.AlignCenter)
        l.addWidget(sub)
        l.addSpacing(10)
        b = button("Görsel seç|Choose image", self.openFiles.emit, "open", "primary")
        b.setMinimumSize(146, 38)
        l.addWidget(b, 0, Qt.AlignCenter)
        l.addSpacing(5)
        note = label("PNG    JPEG    WebP    AVIF    TIFF    BMP", "muted")
        note.setAlignment(Qt.AlignCenter)
        l.addWidget(note)
        lay = QVBoxLayout(self)
        lay.addWidget(self.empty)

    def set_images(self, original, result, fit=True):
        if original is not getattr(self, "reference", None):
            self.before = qimage(original) if original else None
            self.reference = original
        if result is not getattr(self, "rendered", None) or result is None or result is original:
            self.after = qimage(result) if result is not None and result is not original else self.before
            self.rendered = result
        self.empty.setVisible(result is None)
        if fit:
            self.fit()
        self.update()

    def fit(self):
        self.factor = 1
        self.pan = QPointF()
        self.update()

    def area(self):
        return self.width() / 2 if self.mode == "side" else self.width()

    def base(self):
        if not self.after:
            return 1
        return max(
            0.0001, min((self.area() - 42) / self.after.width(), (self.height() - 50) / self.after.height())
        )

    def zoom(self, amount=None, pos=None):
        if not self.after:
            return
        old = self.factor
        if amount is None:
            self.factor = 1 / self.base()
        else:
            self.factor = min(64 / self.base(), max(0.05, self.factor * amount))
        center = QPointF()
        if pos is not None:
            center = QPointF(pos.x() % self.area() - self.area() / 2, pos.y() - self.height() / 2)
        self.pan = center - (center - self.pan) * (self.factor / old)
        self.update()

    def wheelEvent(self, e):
        self.zoom(1.2 ** (e.angleDelta().y() / 120), e.position())

    def target(self):
        scale = self.base() * self.factor
        w, h = self.after.width() * scale, self.after.height() * scale
        return QRectF((self.area() - w) / 2 + self.pan.x(), (self.height() - h) / 2 + self.pan.y(), w, h)

    def unit(self, pos):
        area = self.target()
        x = pos.x() % self.area() if self.mode == "side" else pos.x()
        return (x - area.x()) / area.width(), (pos.y() - area.y()) / area.height()

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(INK["canvas"]))
        p.setRenderHint(QPainter.Antialiasing)
        W, H = self.width(), self.height()
        if not self.after:
            p.setPen(QPen(QColor(INK["line"]), 1, Qt.DashLine))
            p.drawRoundedRect(self.rect().adjusted(17, 17, -17, -17), 12, 12)
            p.translate(W / 2, H / 2 - 75)
            for offset, angle, col in [(-15, -14, "#6173a6"), (15, 12, "#bf7246"), (0, 0, "#ffad69")]:
                p.save()
                p.translate(offset, 0)
                p.rotate(angle)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(col))
                p.drawRoundedRect(QRectF(-39, -30, 78, 60), 8, 8)
                if angle == 0:
                    p.setBrush(QColor("#603529"))
                    p.drawEllipse(QPointF(17, -11), 6, 6)
                    p.drawPolygon(
                        QPolygonF(
                            [QPointF(x, y) for x, y in [(-31, 20), (-12, -9), (5, 10), (14, 1), (31, 20)]]
                        )
                    )
                p.restore()
            p.end()
            return
        rect = self.target()
        scale = rect.width() / self.after.width()
        p.setRenderHint(QPainter.SmoothPixmapTransform, scale < 2)
        self.zoomed.emit(f"{scale*100:.0f}%")
        w = self.area()
        for i in range(2 if self.mode == "side" else 1):
            p.save()
            p.setClipRect(QRectF(i * w, 0, w, H))
            r = rect.translated(i * w, 0)
            p.fillRect(r, QBrush(self.checker))
            img = self.before if self.mode == "before" or (self.mode == "side" and not i) else self.after

            # Before and after use a common normalized viewport.
            # Preserve the reference aspect ratio when a crop or rotation changed it.
            def draw(image):
                if (
                    image is self.after
                    or image.width() * self.after.height() == self.after.width() * image.height()
                ):
                    p.drawImage(r, image)
                else:
                    factor = min(r.width() / image.width(), r.height() / image.height())
                    place = QRectF(0, 0, image.width() * factor, image.height() * factor)
                    place.moveCenter(r.center())
                    p.drawImage(place, image)

            draw(img)
            if self.mode == "split":
                p.save()
                p.setClipRect(QRectF(0, 0, W * self.ratio, H))
                p.fillRect(r, QBrush(self.checker))
                draw(self.before)
                p.restore()
            if self.show_mask and self.overlay and self.brush and self.strokes and self.mode == "after":
                p.save()
                p.setClipRect(r, Qt.IntersectClip)
                for erase, size, pts in self.strokes:
                    pen = QPen(
                        QColor("#ae5fbef7" if erase else "#b6ff633f"),
                        max(1, size * min(r.width(), r.height())),
                    )
                    pen.setCapStyle(Qt.RoundCap)
                    pen.setJoinStyle(Qt.RoundJoin)
                    p.setPen(pen)
                    poly = QPolygonF(
                        [QPointF(r.left() + x * r.width(), r.top() + y * r.height()) for x, y in pts]
                    )
                    if self.shape != "brush" and poly.size():
                        pen.setWidthF(2)
                        p.setPen(pen)
                        p.setBrush(QColor("#3b5fbef7" if erase else "#46ff633f"))
                        if self.shape == "rect":
                            p.drawRect(QRectF(poly[0], poly[-1]).normalized())
                        elif self.shape == "free":
                            p.drawPolygon(poly)
                        else:
                            p.drawEllipse(poly[0], 6, 6)
                    elif poly.size() == 1:
                        p.drawPoint(poly[0])
                    elif poly.size():
                        p.drawPolyline(poly)
                p.restore()
            p.restore()
        if self.mode in ("split", "side"):
            x = int(W * (self.ratio if self.mode == "split" else 0.5))
            p.setPen(QPen(QColor("#edf0fa"), 2))
            p.drawLine(x, 0, x, H)
            if self.mode == "split":
                p.setBrush(QColor("#282e38"))
                p.drawEllipse(QPointF(x, H / 2), 14, 14)
                for sign in (-1, 1):
                    p.drawPolyline(
                        QPolygonF([QPointF(x + sign * a, H / 2 + b) for a, b in [(3, -4), (7, 0), (3, 4)]])
                    )
            for i, s in enumerate(
                (tr("Sabit|Pinned") if self.pinned else tr("Önce|Before"), tr("Sonra|After"))
            ):
                box = QRectF(W - 88 if i else 12, 12, 76, 26)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor("#ce11141b"))
                p.drawRoundedRect(box, 5, 5)
                p.setPen(QColor("#ffffff"))
                p.drawText(box, Qt.AlignCenter, s)
        if self.brush and self.cursor_at and self.mode == "after" and self.shape == "brush":
            r = self.brush * min(rect.width(), rect.height()) / 2
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor("white"), 1.5))
            p.drawEllipse(self.cursor_at, r, r)
        p.end()

    def mousePressEvent(self, e):
        if not self.after:
            return
        self.last = e.position()
        if (
            e.button() == Qt.LeftButton
            and self.mode == "split"
            and abs(self.last.x() - self.width() * self.ratio) < 18
        ):
            self.drag = "split"
        elif self.brush and e.button() in (Qt.LeftButton, Qt.RightButton) and self.mode == "after":
            if not self.target().contains(self.last):
                return
            self.undone.clear()
            self.drag = "draw"
            self.strokes.append(
                [self.erase or e.button() == Qt.RightButton, self.brush, [self.unit(self.last)]]
            )
        else:
            self.drag = "pan"
        self.update()

    def mouseMoveEvent(self, e):
        if not self.after:
            return
        here = e.position()
        u, v = self.unit(here)
        self.cursor_at = here
        if self.drag == "pan":
            self.pan += here - self.last
        elif self.drag == "split":
            self.ratio = max(0.01, min(0.99, here.x() / self.width()))
        elif self.drag == "draw":
            if self.shape == "rect":
                self.strokes[-1][2][1:] = [(u, v)]
            elif self.shape != "point":
                self.strokes[-1][2].append((u, v))
        near = self.mode == "split" and abs(here.x() - self.width() * self.ratio) < 18
        self.setCursor(Qt.SizeHorCursor if near else Qt.CrossCursor if self.brush else Qt.OpenHandCursor)
        self.last = here
        if 0 <= u < 1 and 0 <= v < 1:
            left = (
                self.mode == "before"
                or (self.mode == "split" and here.x() < self.width() * self.ratio)
                or (self.mode == "side" and here.x() < self.area())
            )
            im = self.before if left else self.after
            if im is self.before:
                r = self.target()
                factor = min(r.width() / im.width(), r.height() / im.height())
                u = (u - 0.5) * r.width() / (im.width() * factor) + 0.5
                v = (v - 0.5) * r.height() / (im.height() * factor) + 0.5
                if not 0 <= u < 1 or not 0 <= v < 1:
                    self.inspected.emit("")
                    self.update()
                    return
            x, y = int(u * im.width()), int(v * im.height())
            c = im.pixelColor(x, y)
            self.inspected.emit(f"{x}, {y}    {c.name().upper()}    α {c.alpha()}")
        else:
            self.inspected.emit("")
        if self.drag or self.brush:
            self.update()

    def leaveEvent(self, e):
        self.cursor_at = None
        self.inspected.emit("")
        self.update()

    def mouseReleaseEvent(self, e):
        if self.drag == "draw":
            self.painted.emit()
        self.drag = ""

    def mouseDoubleClickEvent(self, e):
        if self.mode == "split" and abs(e.position().x() - self.width() * self.ratio) < 18:
            self.ratio = 0.5
            self.update()
        elif not self.brush:
            if self.factor == 1:
                self.zoom(None, e.position())
            else:
                self.fit()
