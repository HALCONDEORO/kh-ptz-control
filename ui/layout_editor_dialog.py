"""Administrator-only entry to the hall layout editor."""
import logging

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QDialog, QLabel, QMessageBox, QPushButton, QVBoxLayout

from domain.call_set_policy import OperatingMode

logger = logging.getLogger(__name__)


def build_address_dialog(url: str, parent=None) -> QDialog:
    dialog = QDialog(parent)
    dialog.setWindowTitle("Hall layout editor")
    dialog.setModal(True)
    layout = QVBoxLayout(dialog)
    where = ("this computer only" if url.startswith("http://")
             else "a computer on the hall network")
    text = QLabel(f"Open this address in a browser ({where}):")
    address = QLabel(url)
    address.setObjectName("layoutEditorAddress")
    address.setTextInteractionFlags(Qt.TextSelectableByMouse)
    address.setStyleSheet("font: bold 22px;")
    note = QLabel("Sign in with the administrator password. Closing this window stops "
                  "the editor and applies the saved layout.")
    note.setWordWrap(True)
    close = QPushButton("Close editor")
    close.setMinimumHeight(44)
    close.clicked.connect(dialog.accept)
    for widget in (text, address, note, close):
        layout.addWidget(widget)
    return dialog


def open_layout_editor(window, parent=None, host_factory=None) -> None:
    if window._access_mode_svc.mode is not OperatingMode.ADMIN:
        return
    if window.session_active:
        QMessageBox.warning(parent, "Session Active",
                            "End the session before editing the hall layout.")
        return
    try:
        if host_factory is None:
            from runtime.layout_editor import EditorHost
            host_factory = EditorHost
        host = host_factory(standalone=False)
        url = host.start()
    except Exception as exc:  # noqa: BLE001 - never take the operator app down
        logger.warning("Layout editor not started: %s", exc, exc_info=True)
        QMessageBox.warning(parent, "Hall layout editor", f"The editor could not start:\n{exc}")
        return
    try:
        build_address_dialog(url, parent).exec_()
    finally:
        changed = host.stop()
    if changed:
        from ui.layout_reload import reload_seat_layout
        try:
            reload_seat_layout(window)
        except Exception:  # noqa: BLE001
            logger.exception("Could not apply the new layout")
            QMessageBox.warning(parent, "Hall layout editor",
                                "Saved. Restart the application to apply the new layout.")
