# Copyright (c) 2026 MACD Adaptive Limited.
# Licensed under the MIT License. See LICENSE in the repository root.
from pathlib import Path
from conftest import ensure_real_qt


def test_indicator_retains_warning_until_same_path_confirmed():
    ensure_real_qt()
    from PyQt5.QtWidgets import QApplication
    from core.persistence_status import PersistenceStatus
    from ui.persistence_indicator import PersistenceIndicator
    app = QApplication.instance() or QApplication([])
    state = PersistenceStatus()
    widget = PersistenceIndicator(source=state)
    assert "none this session" in widget.text()
    state.record(Path("private_filename"), confirmed=False)
    state.record(Path("another"), confirmed=True)
    widget.refresh()
    assert "FAILED / UNCONFIRMED" in widget.text()
    assert "private_filename" not in widget.text()
    state.record(Path("private_filename"), confirmed=True)
    widget.refresh()
    assert "FAILED" not in widget.text()
    assert widget.accessibleName() == "Persistence status"
    widget.close()
    widget.deleteLater()
    app.processEvents()


def test_healthy_receipt_retires_itself_but_failure_stays():
    ensure_real_qt()
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QApplication
    from core.persistence_status import PersistenceStatus
    from ui.persistence_indicator import PersistenceIndicator
    app = QApplication.instance() or QApplication([])
    state = PersistenceStatus()
    widget = PersistenceIndicator(source=state, healthy_visible_ms=20)
    widget.show()
    assert not widget.isHidden()

    state.record(Path("seat_names"), confirmed=True)
    widget.refresh()
    assert not widget.isHidden()
    QTest.qWait(150)
    assert widget.isHidden(), "a healthy receipt must retire itself"

    state.record(Path("schedule"), confirmed=False)
    widget.refresh()
    assert not widget.isHidden()
    QTest.qWait(150)
    assert not widget.isHidden(), "a failed save must stay on screen"
    assert "FAILED / UNCONFIRMED" in widget.text()

    widget.close()
    widget.deleteLater()
    app.processEvents()


def test_click_dismisses_a_healthy_receipt_only():
    ensure_real_qt()
    from PyQt5.QtCore import Qt
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QApplication
    from core.persistence_status import PersistenceStatus
    from ui.persistence_indicator import PersistenceIndicator
    app = QApplication.instance() or QApplication([])
    state = PersistenceStatus()
    widget = PersistenceIndicator(source=state, healthy_visible_ms=60000)
    widget.show()
    assert widget.is_healthy()

    QTest.mouseClick(widget, Qt.LeftButton)
    assert widget.isHidden(), "a healthy receipt can be dismissed by clicking it"

    state.record(Path("schedule"), confirmed=False)
    widget.refresh()
    QTest.mouseClick(widget, Qt.LeftButton)
    assert not widget.isHidden(), "a failed save cannot be clicked away"

    widget.close()
    widget.deleteLater()
    app.processEvents()
