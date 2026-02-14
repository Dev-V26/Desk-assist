# friday/waveform.py
import time as _t
import math

from PySide6 import QtCore, QtGui, QtWidgets
from .theme import Theme


class Waveform(QtWidgets.QWidget):
    """
    Equalizer-style bars driven by mic level (0..1).
    Call set_level() from GUI thread (we connect via a signal).
    """
    def __init__(self, bars: int = 42, parent=None):
        super().__init__(parent)
        self.bars = bars
        self.level = 0.0
        self.vals = [0.02] * bars

        self.timer = QtCore.QTimer(self)
        self.timer.setInterval(30)
        self.timer.timeout.connect(self._tick)

        self.setMinimumHeight(120)

    def start(self):
        if not self.timer.isActive():
            self.timer.start()

    def stop(self):
        self.timer.stop()
        self.level = 0.0
        self.vals = [0.02] * self.bars
        self.update()

    @QtCore.Slot(float)
    def set_level(self, lvl: float):
        self.level = max(0.0, min(1.0, float(lvl)))
        if not self.timer.isActive():
            self.timer.start()

    def _tick(self):
        t = _t.time()
        for i in range(self.bars):
            phase = math.sin(t * 4 + i * 0.35) * 0.5 + 0.5
            target = 0.05 + self.level * (0.15 + 0.85 * phase)
            self.vals[i] = self.vals[i] * 0.85 + target * 0.15
        self.update()

    def paintEvent(self, e):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)

        rect = self.rect().adjusted(12, 12, -12, -12)
        w = rect.width()
        h = rect.height()
        bar_w = max(3, w // (self.bars * 2))
        gap = bar_w
        x = rect.left()

        grad = QtGui.QLinearGradient(rect.left(), rect.top(),
                                     rect.right(), rect.bottom())
        grad.setColorAt(0.0, QtGui.QColor(Theme.accent))
        grad.setColorAt(1.0, QtGui.QColor(Theme.accent2))
        p.setPen(QtCore.Qt.NoPen)
        p.setBrush(QtGui.QBrush(grad))

        for i in range(self.bars):
            level = max(0.02, min(1.0, self.vals[i]))
            bh = int(level * h)
            y = rect.bottom() - bh
            r = QtCore.QRect(x, y, bar_w, bh)
            p.drawRoundedRect(r, 3, 3)
            x += bar_w + gap
