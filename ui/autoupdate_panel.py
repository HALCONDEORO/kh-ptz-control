# Copyright (c) 2026 MACD Adaptive Limited.
# Licensed under the MIT License. See LICENSE in the repository root.
"""Config dialog section: check for an update and install it, by hand.

The automatic path is a timer and a gate (see docs/install/AUTOUPDATE.md). This is the
same cycle behind a button, because an operator who is standing in front of the
appliance should be able to see that it is up to date without waiting for 03:30
and without reading a log.

Split on purpose: the panel decides what to show and when a button is enabled;
running the work happens in `perform_check` / `perform_update`, which call the
injected callables directly. `start_check` / `start_update` put those on a
thread and come back to the Qt thread through a signal. Tests and the screenshot
harness use the blocking pair, so neither needs a running event loop.
"""
from __future__ import annotations

import threading
from typing import Callable, Optional, Tuple

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

#: (status, message). status is one of: up_to_date, available, updated,
#: rolled_back, refused, error.
Outcome = Tuple[str, str]

_MUTED = "#5b6470"
_OK = "#1c6b3f"
_WARN = "#8a4b00"
_BAD = "#7a1600"

_STYLES = {
    "up_to_date": _OK,
    "available": _WARN,
    "updated": _OK,
    "rolled_back": _BAD,
    "refused": _MUTED,
    "error": _BAD,
}


class UpdatePanel(QWidget):
    """Two buttons and an honest line about what happened."""

    #: Emitted on the Qt thread when a background action finished.
    finished = pyqtSignal(str, str)

    def __init__(self, *, current_version: str = "", check: Optional[Callable[[], Outcome]] = None,
                 update: Optional[Callable[[], Outcome]] = None, parent=None):
        super().__init__(parent)
        self._check = check
        self._update = update
        self._busy = False
        self._available = False
        self._installed = current_version or "unknown"
        self.finished.connect(self._on_finished)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.status = QLabel(f"Installed {self._installed}. Not checked yet.")
        self.status.setWordWrap(True)
        self.status.setStyleSheet(f"color: {_MUTED}; background: transparent;")
        layout.addWidget(self.status)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.check_button = QPushButton("Check for updates")
        self.check_button.setToolTip("Ask GitHub for the newest published release. Changes nothing.")
        self.check_button.clicked.connect(self.start_check)
        row.addWidget(self.check_button)

        self.update_button = QPushButton("Update now")
        self.update_button.setToolTip(
            "Install the newest published release. It backs up first, checks the app "
            "afterwards, and rolls back on its own if the app does not come up.")
        self.update_button.setEnabled(False)
        self.update_button.clicked.connect(self.start_update)
        row.addWidget(self.update_button)
        row.addStretch(1)
        layout.addLayout(row)

        self.result = QLabel("")
        self.result.setWordWrap(True)
        self.result.setStyleSheet("background: transparent;")
        layout.addWidget(self.result)

    # ── state ────────────────────────────────────────────────────────────────

    @property
    def busy(self) -> bool:
        return self._busy

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        self.check_button.setEnabled(not busy)
        self.update_button.setEnabled(not busy and self._available)
        self.setCursor(Qt.BusyCursor if busy else Qt.ArrowCursor)

    def _show(self, status: str, message: str) -> None:
        colour = _STYLES.get(status, _MUTED)
        if status in ("up_to_date", "available"):
            self.status.setText(f"Installed {self._installed} · checked just now")
        elif status == "updated":
            self.status.setText(f"Installed {self._installed} · updated just now")
        self.result.setText(message)
        self.result.setStyleSheet(f"color: {colour}; background: transparent; font-weight: 600;")
        if status == "available":
            self._available = True
        elif status in ("updated", "up_to_date"):
            self._available = False
        self._set_busy(False)

    # ── blocking actions (tests and the screenshot harness) ──────────────────

    def perform_check(self) -> Outcome:
        if self._check is None:
            return self._fail("no update source is configured on this install")
        try:
            status, message = self._check()
        except Exception as exc:                        # noqa: BLE001
            return self._fail(f"could not check: {exc}")
        self._show(status, message)
        return status, message

    def perform_update(self) -> Outcome:
        if self._update is None:
            return self._fail("no update source is configured on this install")
        try:
            status, message = self._update()
        except Exception as exc:                        # noqa: BLE001
            return self._fail(f"update failed: {exc}")
        self._show(status, message)
        return status, message

    def _fail(self, message: str) -> Outcome:
        self._show("error", message)
        return "error", message

    # ── threaded actions (the app) ───────────────────────────────────────────

    def start_check(self) -> None:
        self._start(self.perform_check, "Checking…")

    def start_update(self) -> None:
        self._start(self.perform_update, "Updating… the app will restart if a new version installs.")

    def _start(self, action: Callable[[], Outcome], busy_text: str) -> None:
        if self._busy:
            return
        self._set_busy(True)
        self.result.setStyleSheet(f"color: {_MUTED}; background: transparent;")
        self.result.setText(busy_text)

        def run() -> None:
            try:
                status, message = action()
            except Exception as exc:                    # noqa: BLE001
                status, message = "error", f"unexpected failure: {exc}"
            try:
                self.finished.emit(status, message)
            except RuntimeError:
                pass                                    # the dialog closed meanwhile

        threading.Thread(target=run, daemon=True).start()

    def _on_finished(self, status: str, message: str) -> None:
        self._show(status, message)


def build_autoupdate_section(layout, *, current_version: str = "", check=None, update=None) -> UpdatePanel:
    """Add the section to a config-dialog layout and hand back the panel."""
    heading = QLabel("Updates")
    heading.setStyleSheet("font-weight: 600; background: transparent;")
    layout.addWidget(heading)
    description = QLabel(
        "Updates are off by default. Checking only asks GitHub; updating installs the "
        "newest published release, keeps a backup, and rolls back by itself if the app "
        "does not start afterwards."
    )
    description.setWordWrap(True)
    description.setStyleSheet(f"color: {_MUTED}; background: transparent;")
    layout.addWidget(description)
    panel = UpdatePanel(current_version=current_version, check=check, update=update)
    layout.addWidget(panel)
    return panel
