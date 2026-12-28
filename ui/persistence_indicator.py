# Copyright (c) 2026 MACD Adaptive Limited.
# Licensed under the MIT License. See LICENSE in the repository root.
"""Read-only session receipt indicator; UI updates stay on the Qt thread."""
from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QLabel

from core.persistence_status import status, observer_failed

#: A healthy receipt confirms something that already went right, so it retires
#: itself instead of sitting over the seat grid for the whole session. A failed
#: or unavailable one is a fact the operator must keep seeing: it never retires.
HEALTHY_VISIBLE_MS = 8000

_FAILED_STYLE = ("QLabel {color: #7a1600; background: #fff0df; "
                 "border: 2px solid #9b3000; padding: 3px; font: bold 12px;}")
_HEALTHY_STYLE = ("QLabel {color: #183c29; background: #eff7f2; "
                  "border: 1px solid #37674a; padding: 3px; font: 12px;}")


class PersistenceIndicator(QLabel):
    def __init__(self, parent=None, *, source=status,
                 healthy_visible_ms: int = HEALTHY_VISIBLE_MS):
        super().__init__(parent)
        self._source = source
        self._healthy_visible_ms = healthy_visible_ms
        self._healthy = True
        self._last_text = ""
        self.setAccessibleName("Persistence status")
        self.setToolTip("This session only. Covers shared JSON and atomic file helpers; "
                        "not camera memory or a hardware power-loss test. "
                        "Click a healthy receipt to hide it; a failed save stays on screen.")
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)
        self._timer.start(500)
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide)
        self.refresh()

    # ── rendering ────────────────────────────────────────────────────────────

    def _show_failure(self, text: str) -> None:
        self._healthy = False
        self._last_text = ""
        self.setText(text)
        self.setStyleSheet(_FAILED_STYLE)
        self._hide_timer.stop()
        self.show()

    def _show_healthy(self, text: str) -> None:
        self._healthy = True
        changed = text != self._last_text
        self._last_text = text
        self.setText(text)
        self.setStyleSheet(_HEALTHY_STYLE)
        if changed:
            # A new confirmation is news: bring the strip back even if the
            # operator dismissed the previous one, then let it retire again.
            self.show()
            self._hide_timer.start(self._healthy_visible_ms)
        elif self.isVisible() and not self._hide_timer.isActive():
            self._hide_timer.start(self._healthy_visible_ms)

    def refresh(self):
        try:
            state = self._source.snapshot()
        except Exception:
            observer_failed.set()
            state = None
        if state is None or observer_failed.is_set():
            self._show_failure(
                "SAVE STATUS UNAVAILABLE | Check logs and storage before continuing")
            return
        last = state.last_confirmed or "none this session"
        if state.unresolved_count or state.overflow:
            count = str(state.unresolved_count) + ("+" if state.overflow else "")
            self._show_failure(f"SAVE FAILED / UNCONFIRMED ({count}) | Last confirmed: {last}")
        else:
            self._show_healthy(f"Last confirmed save: {last}")

    # ── operator dismissal ───────────────────────────────────────────────────

    def is_healthy(self) -> bool:
        return self._healthy

    def mousePressEvent(self, event):
        # Only a healthy receipt can be dismissed; a failed save is a fact the
        # operator must keep seeing, so its click is ignored.
        if self._healthy:
            self._hide_timer.stop()
            self.hide()
        super().mousePressEvent(event)


def install(window):
    """Keep the fixed-design placement out of the main window builder."""
    window._persistence_indicator = PersistenceIndicator(window)
    window._persistence_indicator.setGeometry(350, 1044, 900, 30)
