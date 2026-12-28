"""The first intent of a zoom gesture must not wait for the debounce."""
import os
from pathlib import Path
import subprocess
import sys


def test_first_slider_intent_is_sent_without_waiting_for_the_debounce():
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
# The operator's first movement starts the lens; it must not wait 150 ms.
w.ZoomSlider.setValue(60)
assert entered.wait(1), 'the first intent was not sent on press'
assert calls == [('cam1', 60)], calls
# A later value while the command is in flight coalesces, it does not queue a second send.
w.ZoomSlider.setValue(70)
assert len(calls) == 1, calls
w._zoom_timer.stop()
release.set()
'''
    result = subprocess.run(
        [sys.executable, '-c', script],
        cwd=Path(__file__).resolve().parents[1],
        env=dict(os.environ, QT_QPA_PLATFORM='offscreen'),
        capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stdout + result.stderr
