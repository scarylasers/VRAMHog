"""Start-up splash screen.

Deliberately mirrors HopperDock's splash so the two tools read as a set: dark
panel, pink accent border, logo, name, version, courtesy line.

Unlike HopperDock's, this one does not block. It is shown, the real widget is
built behind it, and it closes once a minimum display time has elapsed --
otherwise a fast start would flash it for 150ms, which looks like a glitch
rather than a splash.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, QElapsedTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from . import APP_NAME, __version__

BG = "#15181e"
ACCENT = "#f5709e"  # picks up the pink of the logo
TEXT = "#ffffff"
DIM = "#8b90a0"

MIN_VISIBLE_MS = 2200
LOGO_PX = 160


class Splash(QWidget):
    def __init__(self) -> None:
        super().__init__()
        from .widget import app_icon  # local import: avoids a circular import

        self.setWindowFlags(
            Qt.SplashScreen | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WA_TranslucentBackground, False)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        # A 2px accent border, drawn as a frame the inner panel sits inside.
        border = QFrame()
        border.setObjectName("border")
        outer.addWidget(border)
        bl = QVBoxLayout(border)
        bl.setContentsMargins(2, 2, 2, 2)

        panel = QFrame()
        panel.setObjectName("panel")
        bl.addWidget(panel)
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(34, 26, 34, 22)
        lay.setSpacing(2)

        logo = QLabel()
        logo.setAlignment(Qt.AlignCenter)
        logo.setPixmap(
            app_icon().pixmap(LOGO_PX, LOGO_PX).scaled(
                LOGO_PX,
                LOGO_PX,
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation,
            )
        )
        lay.addWidget(logo)
        lay.addSpacing(12)

        name = QLabel(APP_NAME)
        name.setAlignment(Qt.AlignCenter)
        f = QFont("Segoe UI", 18)
        f.setBold(True)
        name.setFont(f)
        name.setStyleSheet(f"color:{ACCENT};")
        lay.addWidget(name)

        ver = QLabel(f"v{__version__}  —  Loading…")
        ver.setAlignment(Qt.AlignCenter)
        ver.setFont(QFont("Segoe UI", 10))
        ver.setStyleSheet(f"color:{TEXT};")
        lay.addWidget(ver)
        lay.addSpacing(6)

        by = QLabel("courtesy of @scarylasers")
        by.setAlignment(Qt.AlignCenter)
        fi = QFont("Segoe UI", 8)
        fi.setItalic(True)
        by.setFont(fi)
        by.setStyleSheet(f"color:{DIM};")
        lay.addWidget(by)

        self.setStyleSheet(
            f"""
            #border {{ background:{ACCENT}; }}
            #panel  {{ background:{BG}; }}
            """
        )
        self._clock = QElapsedTimer()

    def start(self) -> None:
        """Show the splash and centre it on the screen holding the cursor."""
        self.adjustSize()
        screen = QApplication.screenAt(self.cursor().pos()) or QApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            self.move(
                geo.center().x() - self.width() // 2,
                geo.center().y() - self.height() // 2,
            )
        self.show()
        self._clock.start()
        QApplication.processEvents()  # paint it before the slow work starts

    def finish(self, then=None) -> None:
        """Close once MIN_VISIBLE_MS has passed, then call `then` if given."""
        remaining = max(0, MIN_VISIBLE_MS - self._clock.elapsed())

        def done() -> None:
            self.close()
            if then is not None:
                then()

        QTimer.singleShot(int(remaining), done)
