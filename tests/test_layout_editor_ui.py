"""Administrator entry and live reload, real Qt widgets, no cameras."""
from types import SimpleNamespace

from conftest import ensure_real_qt

from domain.call_set_policy import OperatingMode
from domain.room_layout import SeatLayout


def test_entry_is_hidden_from_users_and_blocked_in_session(monkeypatch):
    ensure_real_qt()
    from ui import layout_editor_dialog as module

    def forbidden(**kwargs):
        raise AssertionError("editor must not start")

    user = SimpleNamespace(_access_mode_svc=SimpleNamespace(mode=OperatingMode.USER),
                           session_active=False)
    module.open_layout_editor(user, host_factory=forbidden)
    warned = []
    monkeypatch.setattr(module.QMessageBox, "warning", lambda *a: warned.append(a[1]))
    admin = SimpleNamespace(_access_mode_svc=SimpleNamespace(mode=OperatingMode.ADMIN),
                            session_active=True)
    module.open_layout_editor(admin, host_factory=forbidden)
    assert warned == ["Session Active"]


def test_reload_replaces_seat_buttons(monkeypatch):
    ensure_real_qt()
    from PyQt5.QtWidgets import QApplication, QPushButton, QWidget

    from ui import layout_reload
    from ui.layout_seat_wiring import build_layout_seat_buttons

    app = QApplication.instance() or QApplication([])
    seats = [SeatLayout("old", "A", 17, "comments", 80, 100)]
    root = QWidget()
    root.session_active = False
    root._layout_svc = SimpleNamespace(visible_seats=lambda: seats, load=lambda: None)
    root._call_preset_from_button = root._confirm_and_set_preset = lambda preset: None
    root._seat_names = {}
    root._seat_names_ctrl = SimpleNamespace(_undo_stack=[], _restore_seat_names=lambda: None)
    root._build_seat_buttons = lambda: build_layout_seat_buttons(root)
    root._build_seat_buttons()
    root.BtnSession = QPushButton(root)
    monkeypatch.setattr(layout_reload, "load_names_data",
                        lambda: {"names": [], "seats": {"new": "Ana"}})
    seats[:] = [SeatLayout("new", "B1", 18, "comments", 200, 100)]
    layout_reload.reload_seat_layout(root)
    assert list(root._seat_registry.by_id) == ["new"]
    assert root.Seat18.text() == "B1" and not hasattr(root, "Seat17")
    assert root._seat_names == {"new": "Ana"}
    root.close()
    app.processEvents()
