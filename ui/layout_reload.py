"""Rebuild the seat buttons from the saved master. Only outside a session."""
from config import load_names_data
from ui.widgets import GoButton


def reload_seat_layout(window) -> None:
    if window.session_active:
        raise RuntimeError("The hall layout cannot change during a session")
    window._layout_svc.load()
    old = list(window._seat_registry.by_id.values())
    for name, value in list(vars(window).items()):
        if name.startswith("Seat") and value in old:
            delattr(window, name)
    for button in old:
        if GoButton._active_button is button:
            GoButton._active_button = None
        GoButton._saving_buttons.discard(button)
        button.hide()
        button.setParent(None)
        button.deleteLater()
    window._seat_names.clear()
    window._seat_names.update(load_names_data()["seats"])
    window._seat_names_ctrl._undo_stack.clear()
    window._build_seat_buttons()
    for button in window._seat_registry.by_id.values():
        # Same stacking as at startup: below the controls built after the seats.
        button.stackUnder(window.BtnSession)
        button.show()
    window._seat_names_ctrl._restore_seat_names()
