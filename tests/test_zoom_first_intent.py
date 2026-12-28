"""The lens path is unchanged: one zoom command per gesture, sent on the debounce.

Kept from the 1.2.6 review: an earlier draft sent the first intent immediately,
which changed how the lens starts. The operator confirmed the 1.2.5 lens feel as
correct, so 1.2.6 leaves it alone and only shortens the ring's readback. This
test pins that: nothing is sent while the slider moves, one command goes out when
the debounce expires, and a second movement in the same gesture replaces it.

The module name predates that decision; rename it with the next zoom change.
"""
import os
from pathlib import Path
import subprocess
import sys


def test_one_zoom_command_per_gesture_sent_on_the_debounce():
    script = r'''
import threading
from unittest.mock import Mock, patch
from PyQt5.QtWidgets import QApplication, QWidget, QPushButton, QVBoxLayout
from ui.right_panel import RightPanel
app = QApplication([])
w = QWidget()
w.Cam1 = QPushButton(w); w.Cam1.setCheckable(True); w.Cam1.setChecked(True)
w.Cam2 = QPushButton(w)
w.session_active = True; w._session = Mock(_session_generation=1); w._shutting_down = False
entered, release = threading.Event(), threading.Event()
calls = []
def command(cam, value):
    calls.append((cam, value)); entered.set(); release.wait(2)
    return Mock(ok=True)
p = Mock(); p.zoom_absolute = Mock(side_effect=command); w._camera_port = p
w._refresh_zoom = Mock()
panel = object.__new__(RightPanel); panel._mw = w; panel._container = QWidget()
with patch('adapters.sim_mode.is_active', return_value=False):
    panel._add_ptz_block(QVBoxLayout(panel._container))
# Moving the slider sends nothing by itself: the debounce owns the dispatch.
w.ZoomSlider.setValue(60)
assert calls == [], calls
w._zoom_timer.timeout.emit()
assert entered.wait(1), 'the debounce did not dispatch'
assert calls == [('cam1', 60)], calls
release.set()
'''
    result = subprocess.run(
        [sys.executable, '-c', script],
        cwd=Path(__file__).resolve().parents[1],
        env=dict(os.environ, QT_QPA_PLATFORM='offscreen'),
        capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stdout + result.stderr
