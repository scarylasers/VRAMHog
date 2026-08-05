"""Frameless, always-on-top GPU monitor widget (PySide6)."""

from __future__ import annotations

import sys
from collections import deque
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QPoint
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from . import APP_NAME, autostart
from .gpu_reader import GpuReader, GpuSummary
from .gpu_map import build_luid_map
from .process_reader import ProcessReader
from .process_labeler import ProcessLabeler

GB = 1024 ** 3
TOP_N = 3  # processes shown per GPU
HISTORY = 60  # util samples kept for the sparkline (~2 min at 2s)

# Dark palette
BG = "#13151a"
CARD_BG = "#1c1f27"
FG = "#e6e8ee"
DIM = "#8b90a0"
TRACK = "#2a2e38"
ACCENT = "#f5709e"  # the splash pink, reused for the app name

# Ink used for text sitting ON a filled bar. The pinks are light enough that
# white-on-pink is unreadable, so the bar label is drawn twice, clipped: light
# over the dark track, this dark ink over the fill. See Bar.paintEvent.
INK_ON_FILL = "#2a1119"


def _bar_color(frac: float) -> str:
    """Soft pink -> hot pink -> red as a bar fills.

    Load is still readable at a glance from colour alone; it just runs through
    the brand palette rather than the usual green/amber/red.
    """
    if frac < 0.6:
        return "#f7a0b8"
    if frac < 0.85:
        return "#f5709e"
    return "#e8384f"


class Bar(QWidget):
    """A thin labeled progress bar drawn manually for full color control."""

    def __init__(self, height: int = 14) -> None:
        super().__init__()
        self._frac = 0.0
        self._text = ""
        self.setFixedHeight(height)
        self.setMinimumWidth(180)

    def set(self, frac: float, text: str) -> None:
        self._frac = max(0.0, min(1.0, frac))
        self._text = text
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt signature)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect().adjusted(0, 0, -1, -1)
        radius = r.height() / 2
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(TRACK))
        p.drawRoundedRect(r, radius, radius)
        fill = None
        if self._frac > 0:
            fill = r.adjusted(0, 0, -(int(r.width() * (1 - self._frac))), 0)
            p.setBrush(QColor(_bar_color(self._frac)))
            p.drawRoundedRect(fill, radius, radius)

        f = QFont("Segoe UI", 8)
        f.setBold(True)
        p.setFont(f)
        text_rect = r.adjusted(8, 0, -8, 0)
        flags = Qt.AlignVCenter | Qt.AlignLeft

        # Draw the label twice, clipped, so it stays legible whichever side of
        # the fill boundary each glyph lands on.
        p.setPen(QColor(FG))
        p.drawText(text_rect, flags, self._text)
        if fill is not None:
            p.setClipRect(fill)
            p.setPen(QColor(INK_ON_FILL))
            p.drawText(text_rect, flags, self._text)
            p.setClipping(False)
        p.end()


class Sparkline(QWidget):
    """Tiny filled line chart of recent utilization (0-100)."""

    def __init__(self, height: int = 26) -> None:
        super().__init__()
        self._data: deque[float] = deque(maxlen=HISTORY)
        self.setFixedHeight(height)
        self.setMinimumWidth(180)

    def push(self, value: float) -> None:
        self._data.append(max(0.0, min(100.0, value)))
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect().adjusted(0, 0, -1, -1)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(TRACK))
        p.drawRoundedRect(r, 4, 4)
        n = len(self._data)
        if n < 2:
            p.end()
            return
        w, h = r.width(), r.height()
        step = w / (HISTORY - 1)
        x0 = w - (n - 1) * step  # right-align newest sample
        pts = [
            (x0 + i * step, r.bottom() - (v / 100.0) * (h - 2))
            for i, v in enumerate(self._data)
        ]
        line = QPainterPath()
        line.moveTo(*pts[0])
        for x, y in pts[1:]:
            line.lineTo(x, y)
        fill = QPainterPath(line)
        fill.lineTo(pts[-1][0], r.bottom())
        fill.lineTo(pts[0][0], r.bottom())
        fill.closeSubpath()
        latest = self._data[-1]
        col = QColor(_bar_color(latest / 100.0))
        fill_col = QColor(col)
        fill_col.setAlpha(60)
        p.setBrush(fill_col)
        p.setPen(Qt.NoPen)
        p.drawPath(fill)
        pen = p.pen()
        pen.setColor(col)
        pen.setWidthF(1.5)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawPath(line)
        p.end()


class GpuCard(QFrame):
    """One GPU's summary + utilization history + top processes."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(5)

        header = QHBoxLayout()
        self.title = QLabel("GPU")
        self.title.setStyleSheet(f"color:{FG}; font-weight:600;")
        self.stats = QLabel("")
        self.stats.setStyleSheet(f"color:{DIM};")
        self.stats.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        header.addWidget(self.title)
        header.addStretch()
        header.addWidget(self.stats)
        lay.addLayout(header)

        self.util_bar = Bar()
        self.spark = Sparkline()
        self.vram_bar = Bar()
        lay.addWidget(self.util_bar)
        lay.addWidget(self.spark)
        lay.addWidget(self.vram_bar)

        self.procs = QLabel("")
        self.procs.setStyleSheet(f"color:{DIM}; font-size:11px;")
        self.procs.setTextFormat(Qt.PlainText)
        lay.addWidget(self.procs)

    def update_data(self, g: GpuSummary, proc_lines: list[str]) -> None:
        self.title.setText(f"GPU {g.index}  {g.name}")
        self.stats.setText(f"{g.temp_c}°C   {g.power_w:.0f} W")
        self.util_bar.set(g.util_pct / 100.0, f"Util  {g.util_pct}%")
        self.spark.push(g.util_pct)
        used_gb, total_gb = g.mem_used / GB, g.mem_total / GB
        frac = g.mem_used / g.mem_total if g.mem_total else 0
        self.vram_bar.set(frac, f"VRAM  {used_gb:.1f} / {total_gb:.1f} GB")
        self.procs.setText(
            "\n".join(proc_lines) if proc_lines else "  (no tracked processes)"
        )


class MiniGpuCard(QFrame):
    """Compact per-GPU view: just the util + VRAM bars, inline."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 5, 8, 5)
        lay.setSpacing(3)
        self.util_bar = Bar(height=16)
        self.vram_bar = Bar(height=16)
        lay.addWidget(self.util_bar)
        lay.addWidget(self.vram_bar)

    def update_data(self, g: GpuSummary) -> None:
        self.util_bar.set(g.util_pct / 100.0, f"GPU{g.index}  {g.util_pct}%")
        used_gb, total_gb = g.mem_used / GB, g.mem_total / GB
        frac = g.mem_used / g.mem_total if g.mem_total else 0
        self.vram_bar.set(frac, f"{used_gb:.1f} / {total_gb:.0f} GB")


def resource_path(relative: str) -> Path:
    """Locate a bundled data file, both from source and from a frozen build.

    PyInstaller unpacks one-file builds into a fresh `sys._MEIPASS` temp dir on
    every launch, so paths must be resolved at runtime, never cached to disk.
    """
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return Path(base) / relative
    return Path(__file__).resolve().parent.parent / relative


def _drawn_icon() -> QIcon:
    """Fallback icon, drawn in code, if the .ico is missing from the build."""
    pix = QPixmap(32, 32)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor("#3fb950"))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(3, 8, 26, 16, 3, 3)
    p.setBrush(QColor("#13151a"))
    for x in (7, 13, 19):
        p.drawRect(x, 12, 3, 8)
    p.end()
    return QIcon(pix)


def app_icon() -> QIcon:
    """The bunny-pig, from assets/vramhog.ico, with a drawn fallback."""
    ico = resource_path("assets/vramhog.ico")
    if ico.exists():
        icon = QIcon(str(ico))
        if not icon.isNull():
            return icon
    return _drawn_icon()


# Kept as an alias: several call sites want "the plain, non-percentage icon".
make_icon = app_icon


# Tray-number palette: the logo's pink, with a deep red numeral. Deep rather
# than bright red because at 16px on a light pink field, a bright red loses
# too much contrast to read at a glance.
TRAY_BG = QColor("#f7a0b8")
TRAY_FG = QColor("#b3122c")


def render_util_icon(pct: int) -> QIcon:
    """Render a utilization percentage as a tray icon: red number on pink."""
    pct = max(0, min(100, int(pct)))
    pix = QPixmap(64, 64)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.TextAntialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(TRAY_BG)
    p.drawRoundedRect(1, 1, 62, 62, 16, 16)
    txt = str(pct)
    f = QFont("Segoe UI")
    f.setBold(True)
    f.setPixelSize(40 if len(txt) < 3 else 31)  # shrink for "100"
    p.setFont(f)
    p.setPen(TRAY_FG)
    p.drawText(pix.rect(), Qt.AlignCenter, txt)
    p.end()
    return QIcon(pix)


class MonitorWidget(QWidget):
    def __init__(
        self,
        interval_ms: int,
        on_move=None,
        compact: bool = False,
        on_compact=None,
        tray_percent: bool = True,
        on_tray_percent=None,
        splash: bool = True,
        on_splash=None,
    ) -> None:
        super().__init__()
        self._on_move = on_move
        self._on_compact = on_compact
        self._on_tray_percent = on_tray_percent
        self._on_splash = on_splash
        self.splash_enabled = splash
        self.compact = compact
        self.tray_percent = tray_percent
        self._drag_offset: QPoint | None = None

        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        )
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(app_icon())
        self.setAttribute(Qt.WA_TranslucentBackground, False)

        self.reader = GpuReader()
        self.reader.init()
        luid_map = build_luid_map(self.reader.names()) if self.reader.available else {}
        self.proc_reader = ProcessReader(luid_map)
        self.labeler = ProcessLabeler()
        self._tick_count = 0

        self._build_ui()
        self._build_tray()
        self.set_compact(self.compact, save=False)
        self.refresh()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(interval_ms)

    # ---------- UI construction ----------
    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(1, 1, 1, 1)
        outer.setSpacing(0)

        title = QWidget()
        title.setObjectName("titlebar")
        tl = QHBoxLayout(title)
        tl.setContentsMargins(10, 4, 6, 4)
        # The window is frameless, so Windows draws no titlebar and no window
        # icon. Put the logo in our own title strip instead -- setWindowIcon
        # alone has no surface to appear on here.
        logo = QLabel()
        logo.setPixmap(app_icon().pixmap(16, 16))
        logo.setFixedWidth(20)
        name = QLabel(APP_NAME)
        name.setStyleSheet(f"color:{ACCENT}; font-weight:700;")
        self.status = QLabel("")
        self.status.setStyleSheet(f"color:{DIM};")
        btn_min = QPushButton("–")
        btn_close = QPushButton("✕")
        for b in (btn_min, btn_close):
            b.setFixedSize(22, 20)
            b.setCursor(Qt.PointingHandCursor)
        btn_min.clicked.connect(self.hide_to_tray)
        btn_close.clicked.connect(QApplication.quit)
        tl.addWidget(logo)
        tl.addWidget(name)
        tl.addWidget(self.status)
        tl.addStretch()
        tl.addWidget(btn_min)
        tl.addWidget(btn_close)
        self._title_bar = title
        outer.addWidget(title)

        body = QWidget()
        body.setObjectName("body")
        self.body_lay = QVBoxLayout(body)
        self.body_lay.setContentsMargins(8, 8, 8, 8)
        self.body_lay.setSpacing(8)
        self.cards: list[GpuCard] = []
        self.message = QLabel("")
        self.message.setStyleSheet(f"color:{DIM}; padding:12px;")
        self.message.setAlignment(Qt.AlignCenter)
        self.message.hide()
        self.body_lay.addWidget(self.message)
        self._body = body
        outer.addWidget(body)

        # compact view: just the bars, inline, side by side
        self.compact_container = QWidget()
        self.compact_container.setObjectName("body")
        self.compact_lay = QHBoxLayout(self.compact_container)
        self.compact_lay.setContentsMargins(6, 6, 6, 6)
        self.compact_lay.setSpacing(6)
        self.minis: list[MiniGpuCard] = []
        outer.addWidget(self.compact_container)

        self.setStyleSheet(
            f"""
            #titlebar {{ background:{CARD_BG}; }}
            #body {{ background:{BG}; }}
            #card {{ background:{CARD_BG}; border-radius:8px; }}
            QPushButton {{ background:transparent; color:{DIM}; border:none;
                           font-size:12px; border-radius:4px; }}
            QPushButton:hover {{ background:{TRACK}; color:{FG}; }}
            """
        )

    def _build_tray(self) -> None:
        self.tray = QSystemTrayIcon(app_icon(), self)
        self.tray.setToolTip(APP_NAME)
        menu = QMenu()
        act_show = QAction("Restore", self)
        self.act_compact = QAction("Compact view", self, checkable=True)
        self.act_compact.setChecked(self.compact)
        self.act_tray_pct = QAction("Show GPU% on tray icon", self, checkable=True)
        self.act_tray_pct.setChecked(self.tray_percent)
        self.act_autostart = QAction("Start with Windows", self, checkable=True)
        self.act_autostart.setChecked(autostart.is_enabled())
        self.act_splash = QAction("Show splash on start", self, checkable=True)
        self.act_splash.setChecked(self.splash_enabled)
        act_quit = QAction("Quit", self)
        act_show.triggered.connect(self.restore)
        self.act_compact.toggled.connect(self.set_compact)
        self.act_tray_pct.toggled.connect(self.set_tray_percent)
        self.act_autostart.toggled.connect(self.set_autostart)
        self.act_splash.toggled.connect(self.set_splash)
        act_quit.triggered.connect(QApplication.quit)
        menu.addAction(act_show)
        menu.addAction(self.act_compact)
        menu.addAction(self.act_tray_pct)
        menu.addAction(self.act_autostart)
        menu.addAction(self.act_splash)
        menu.addSeparator()
        menu.addAction(act_quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._tray_activated)
        self.tray.show()

    def set_splash(self, enabled: bool) -> None:
        """Toggle the start-up splash. Takes effect on the next launch."""
        self.splash_enabled = bool(enabled)
        if self._on_splash:
            self._on_splash(self.splash_enabled)

    def set_autostart(self, enabled: bool) -> None:
        """Create/remove the Startup shortcut, then reflect what actually happened.

        `set_enabled` returns the resulting state rather than the requested one,
        so a failure (locked-down profile, missing pywin32) un-ticks the box
        instead of silently lying to the user.
        """
        actual = autostart.set_enabled(bool(enabled))
        if actual != bool(enabled):
            self.act_autostart.blockSignals(True)
            self.act_autostart.setChecked(actual)
            self.act_autostart.blockSignals(False)
            self.tray.showMessage(
                APP_NAME,
                "Couldn't change the Windows startup setting.",
                QSystemTrayIcon.Warning,
                4000,
            )

    # ---------- behaviour ----------
    def _ensure_cards(self, n: int) -> None:
        while len(self.cards) < n:
            c = GpuCard()
            self.cards.append(c)
            self.body_lay.addWidget(c)
        while len(self.minis) < n:
            m = MiniGpuCard()
            self.minis.append(m)
            self.compact_lay.addWidget(m)

    def refresh(self) -> None:
        gpus = self.reader.read()
        if not self.reader.available:
            # Compact view has no room for an explanation, so drop back to the
            # full card view -- otherwise the error is invisible.
            if self.compact:
                self.set_compact(False, save=False)
            self.message.setText(
                "No NVIDIA GPU found.\n\n"
                f"{APP_NAME} reads NVIDIA's driver directly.\n"
                "Check that an NVIDIA GPU is present and its\n"
                "official driver is installed.\n\n"
                f"({self.reader.error or 'NVML did not respond'})"
            )
            self.message.show()
            self.adjustSize()
            return
        self.message.hide()
        self._ensure_cards(len(gpus))

        by_gpu = self.proc_reader.read(min_bytes=20 * 1024 * 1024)
        self._tick_count += 1
        if self._tick_count % 30 == 0:  # periodic cache cleanup (~1 min at 2s)
            live = {pv.pid for procs in by_gpu.values() for pv in procs}
            self.labeler.forget_dead(live)

        for i, g in enumerate(gpus):
            procs = by_gpu.get(g.index, [])[:TOP_N]
            lines = [
                f"  • {self.labeler.label(pv.pid):<20}{pv.mem_bytes / GB:5.2f} GB"
                + (f"  {pv.util_pct:>2}%" if pv.util_pct else "")
                for pv in procs
            ]
            self.cards[i].update_data(g, lines)
            self.minis[i].update_data(g)

        hottest = max((g.util_pct for g in gpus), default=0)
        self.status.setText(f"{hottest}% max")
        self.tray.setToolTip(
            f"{APP_NAME} — " + "  ".join(f"GPU{g.index} {g.util_pct}%" for g in gpus)
        )
        if self.tray_percent:
            self.tray.setIcon(render_util_icon(hottest))
        self.adjustSize()

    def set_compact(self, compact: bool, save: bool = True) -> None:
        """Switch between the full card view and the compact inline-bars view."""
        self.compact = bool(compact)
        self._title_bar.setVisible(not self.compact)
        self._body.setVisible(not self.compact)
        self.compact_container.setVisible(self.compact)
        # reset constraints, then re-fix width only in full mode
        self.setMinimumSize(0, 0)
        self.setMaximumSize(16777215, 16777215)
        if not self.compact:
            self.setFixedWidth(360)
        if self.act_compact.isChecked() != self.compact:
            self.act_compact.blockSignals(True)
            self.act_compact.setChecked(self.compact)
            self.act_compact.blockSignals(False)
        self.layout().activate()
        self.adjustSize()
        if save and self._on_compact:
            self._on_compact(self.compact)

    def set_tray_percent(self, enabled: bool, save: bool = True) -> None:
        """Toggle rendering live GPU%% as the tray icon vs the plain app icon."""
        self.tray_percent = bool(enabled)
        if not self.tray_percent:
            self.tray.setIcon(make_icon())
        if self.act_tray_pct.isChecked() != self.tray_percent:
            self.act_tray_pct.blockSignals(True)
            self.act_tray_pct.setChecked(self.tray_percent)
            self.act_tray_pct.blockSignals(False)
        if save and self._on_tray_percent:
            self._on_tray_percent(self.tray_percent)

    def hide_to_tray(self) -> None:
        self.hide()

    def restore(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _tray_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.Trigger:
            self.restore() if not self.isVisible() else self.hide_to_tray()

    # ---------- dragging a frameless window ----------
    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self._drag_offset = (
                event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            )

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._drag_offset = None
        if self._on_move:
            self._on_move(self.x(), self.y())

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        # Double-click toggles between full and compact views.
        self.set_compact(not self.compact)

    def closeEvent(self, event) -> None:  # noqa: N802
        self.reader.shutdown()
        self.proc_reader.close()
        super().closeEvent(event)
