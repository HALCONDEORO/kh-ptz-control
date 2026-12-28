"""A zoom readback must wait for the lens to stop, not read at ACK time.

A VISCA absolute zoom is acknowledged while the lens is still travelling, so a
position read at ACK time is an intermediate value. Reading it into the hidden
slider made the ring snap back to that intermediate value, which read as "the
press did nothing" and forced a second press.
"""
import os
from pathlib import Path
import subprocess
import sys


def test_zoom_observation_waits_for_the_lens_to_settle():
    script = r'''
import threading, time
from unittest.mock import Mock, patch
from PyQt5.QtWidgets import QApplication, QWidget, QPushButton, QVBoxLayout
from ui.right_panel import RightPanel
app = QApplication([])
w = QWidget()
w.Cam1 = QPushButton(w); w.Cam1.setCheckable(True); w.Cam1.setChecked(True)
w.Cam2 = QPushButton(w)
w.session_active = True; w._session = Mock(_session_generation=1); w._shutting_down = False
entered, release = threading.Event(), threading.Event()
def command(cam, value):
    entered.set(); release.wait(2)
    return Mock(ok=True)
p = Mock(); p.zoom_absolute = Mock(side_effect=command); w._camera_port = p
w._refresh_zoom = Mock()
panel = object.__new__(RightPanel); panel._mw = w; panel._container = QWidget()
with patch('adapters.sim_mode.is_active', return_value=False):
    panel._add_ptz_block(QVBoxLayout(panel._container))
w.ZoomSlider.setValue(77); w._zoom_timer.stop()  # sent on press by the leading edge
assert entered.wait(1)
release.set()
for _ in range(200):
    app.processEvents(); time.sleep(.005)
    if not panel._zoom_dispatcher._running: break
p.zoom_absolute.assert_called_once_with('cam1', 77)
# Acknowledged, but the lens may still be travelling: no observation yet.
p.invalidate_zoom.assert_not_called()
w._refresh_zoom.assert_not_called()
assert w.ZoomValueLabel.text() == '77%'
assert panel._zoom_settle_timer.isActive()
# Once the settle window elapses the observed value is read.
panel._zoom_settle_timer.timeout.emit()
p.invalidate_zoom.assert_called_once_with(1)
w._refresh_zoom.assert_called_once()
'''
    result = subprocess.run(
        [sys.executable, '-c', script],
        cwd=Path(__file__).resolve().parents[1],
        env=dict(os.environ, QT_QPA_PLATFORM='offscreen'),
        capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stdout + result.stderr
