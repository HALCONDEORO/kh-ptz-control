"""One confirmed zoom in flight, with only the latest pending UI intent."""
import logging
import threading

from PyQt5.QtCore import QObject, Qt, pyqtSignal

logger = logging.getLogger(__name__)


class ZoomDispatcher(QObject):
    finished = pyqtSignal()
    settled = pyqtSignal(str)

    def __init__(self, current_session, parent=None):
        super().__init__(parent)
        self._current_session = current_session
        self._running = False
        self._pending = None
        self._retry = None
        self._retried = False
        self._last_ok = True
        self.finished.connect(self._complete, Qt.QueuedConnection)

    def is_running(self) -> bool:
        """True while a zoom command is in flight."""
        return self._running

    def submit(self, port, camera_id, value):
        generation = self._current_session()
        if generation is None:
            return
        request = (generation, port, camera_id, value)
        # A new intent is a new decision: it gets its own retry allowance.
        self._retried = False
        self._retry = None
        if self._running:
            self._pending = request
        else:
            self._start(request)

    def _start(self, request):
        generation, port, camera_id, value = request
        if generation != self._current_session():
            return
        self._running = True
        self._inflight = request

        def run():
            ok = False
            try:
                result = port.zoom_absolute(camera_id, value)
                ok = bool(getattr(result, 'ok', True))
            except Exception:
                logger.exception('Confirmed zoom failed')
            finally:
                # A STOP drains the worker queue and fails any command still
                # waiting in it, so the lens never moved. That is not the
                # operator changing his mind: it is his zoom being discarded.
                self._last_ok = ok
                try:
                    self.finished.emit()
                except RuntimeError:
                    # The UI owner was deleted while the port call completed.
                    pass

        threading.Thread(target=run, daemon=True).start()

    def discard_intent(self):
        """An explicit STOP ALL ends the zoom intent: never replay it."""
        self._pending = None
        self._retry = None
        self._retried = True

    def _complete(self):
        self._running = False
        retry = None
        if not self._last_ok and not self._retried:
            # One more attempt for the intent the operator set. The next STOP
            # is already queued ahead of it, so the lens stops first and then
            # goes to the position he asked for.
            retry, self._retried = self._inflight, True
        request, self._pending = self._pending, None
        if request is None:
            request = retry
        if request is not None:
            self._start(request)
        elif self._inflight[0] == self._current_session():
            self.settled.emit(self._inflight[2])
