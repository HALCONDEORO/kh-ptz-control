"""A zoom the STOP queue drained must not be silently lost.

A STOP drains the camera worker queue and fails every command still waiting in
it. The joystick sends a STOP on every release, so a zoom queued behind joystick
motion was discarded without the lens moving: the operator pressed again.
"""
import time
from unittest.mock import Mock

import pytest


@pytest.fixture(scope='module')
def qapp():
    from PyQt5.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _drain(app, dispatcher, settled, timeout=2.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        app.processEvents()
        if not dispatcher._running and settled:
            return
        time.sleep(.005)
    app.processEvents()


def test_zoom_command_failed_by_a_stop_is_sent_once_more(qapp):
    from ui.zoom_dispatch import ZoomDispatcher

    calls = []

    def command(camera_id, value):
        calls.append((camera_id, value))
        return Mock(ok=len(calls) > 1)  # first attempt dropped by a STOP

    dispatcher = ZoomDispatcher(lambda: 1)
    settled = []
    dispatcher.settled.connect(settled.append)
    dispatcher.submit(Mock(zoom_absolute=command), 'cam1', 40)
    _drain(qapp, dispatcher, settled)
    assert calls == [('cam1', 40), ('cam1', 40)]
    assert settled == ['cam1']


def test_successful_zoom_is_never_sent_twice(qapp):
    from ui.zoom_dispatch import ZoomDispatcher

    calls = []

    def command(camera_id, value):
        calls.append((camera_id, value))
        return Mock(ok=True)

    dispatcher = ZoomDispatcher(lambda: 1)
    settled = []
    dispatcher.settled.connect(settled.append)
    dispatcher.submit(Mock(zoom_absolute=command), 'cam1', 40)
    _drain(qapp, dispatcher, settled)
    assert calls == [('cam1', 40)]
    assert settled == ['cam1']


def test_a_new_intent_supersedes_the_retry(qapp):
    import threading
    from ui.zoom_dispatch import ZoomDispatcher

    entered, release = threading.Event(), threading.Event()
    calls = []

    def command(camera_id, value):
        calls.append((camera_id, value))
        if len(calls) == 1:
            entered.set()
            release.wait(2)
            return Mock(ok=False)  # dropped by a STOP
        return Mock(ok=True)

    dispatcher = ZoomDispatcher(lambda: 1)
    settled = []
    dispatcher.settled.connect(settled.append)
    port = Mock(zoom_absolute=command)
    dispatcher.submit(port, 'cam1', 40)
    assert entered.wait(1)
    dispatcher.submit(port, 'cam1', 60)
    release.set()
    _drain(qapp, dispatcher, settled)
    assert calls == [('cam1', 40), ('cam1', 60)]
    assert settled == ['cam1']


def test_stop_all_discards_the_intent_so_it_is_never_replayed(qapp):
    """STOP ALL ends the intent: an in-flight zoom is not sent again."""
    import threading
    from ui.zoom_dispatch import ZoomDispatcher

    entered, release = threading.Event(), threading.Event()
    calls = []

    def command(camera_id, value):
        calls.append((camera_id, value))
        entered.set()
        release.wait(2)
        return Mock(ok=False)  # drained by the STOP ALL

    dispatcher = ZoomDispatcher(lambda: 1)
    settled = []
    dispatcher.settled.connect(settled.append)
    dispatcher.submit(Mock(zoom_absolute=command), 'cam1', 40)
    assert entered.wait(1)
    dispatcher.discard_intent()
    release.set()
    _drain(qapp, dispatcher, settled)
    assert calls == [('cam1', 40)]
    assert settled == ['cam1']


def test_a_new_intent_after_stop_all_still_gets_its_retry(qapp):
    """Discarding one intent must not switch retries off for the next one."""
    from ui.zoom_dispatch import ZoomDispatcher

    calls = []

    def command(camera_id, value):
        calls.append((camera_id, value))
        return Mock(ok=len(calls) > 1)

    dispatcher = ZoomDispatcher(lambda: 1)
    dispatcher.discard_intent()
    settled = []
    dispatcher.settled.connect(settled.append)
    dispatcher.submit(Mock(zoom_absolute=command), 'cam1', 70)
    _drain(qapp, dispatcher, settled)
    assert calls == [('cam1', 70), ('cam1', 70)]
    assert settled == ['cam1']


def test_request_camera_stop_discards_the_zoom_intent():
    """The operator STOP ALL route clears the intent before the stops go out."""
    from unittest.mock import Mock
    from ui.stop_all_wiring import request_camera_stop

    window = Mock()
    request_camera_stop(window)
    window._right_panel._zoom_dispatcher.discard_intent.assert_called_once_with()
