"""Offline layout-edit transactions. No camera or operator-runtime access."""
from __future__ import annotations

import hashlib
import json
import os
import stat
import secrets
import threading
import time
from contextlib import nullcontext
from dataclasses import dataclass
from pathlib import Path

from application.layout_service import LayoutService


@dataclass
class EditorError(Exception):
    code: str
    status: int = 409


def validate_document(document: dict) -> dict:
    """Accept only the current layout schema, never silently coerce bad fields."""
    root_fields = {"schema_version", "room_id", "room_name", "screen_width", "screen_height", "seats"}
    seat_fields = {"id", "label", "preset", "camera_role", "x", "y", "row", "column",
                   "type", "visible", "locked", "calibrated"}
    if not isinstance(document, dict) or set(document) != root_fields:
        raise EditorError("invalid_document", 422)
    if type(document["schema_version"]) is not int or document["schema_version"] != 1:
        raise EditorError("unsupported_schema", 422)
    for key in ("room_id", "room_name"):
        if not isinstance(document[key], str) or not 1 <= len(document[key]) <= 120:
            raise EditorError("invalid_room", 422)
    for key in ("screen_width", "screen_height"):
        if type(document[key]) is not int or not 100 <= document[key] <= 10000:
            raise EditorError("invalid_dimensions", 422)
    seats = document["seats"]
    if not isinstance(seats, list) or len(seats) > 1000:
        raise EditorError("invalid_seats", 422)
    seen = set()
    bindings = set()
    for seat in seats:
        if not isinstance(seat, dict) or set(seat) - seat_fields or seat_fields - set(seat) - {"row", "column"}:
            raise EditorError("invalid_seat", 422)
        for key in ("id", "label", "camera_role", "type"):
            if not isinstance(seat[key], str) or not 1 <= len(seat[key]) <= 120:
                raise EditorError("invalid_seat_text", 422)
        if seat["id"] in seen:
            raise EditorError("duplicate_id", 422)
        seen.add(seat["id"])
        for key in ("visible", "locked", "calibrated"):
            if type(seat[key]) is not bool:
                raise EditorError("invalid_seat_flag", 422)
        for key in ("x", "y"):
            if type(seat[key]) is not int:
                raise EditorError("invalid_position", 422)
            limit = document["screen_width" if key == "x" else "screen_height"]
            if not 0 <= seat[key] <= limit - 40:
                raise EditorError("outside_layout", 422)
        for key in ("row", "column"):
            value = seat.get(key)
            if value is not None and (type(value) is not int or not 1 <= value <= 1000):
                raise EditorError("invalid_row_column", 422)
        preset = seat["preset"]
        if type(preset) is not int or not 0 <= preset <= 132:
            raise EditorError("invalid_preset", 422)
        if preset:
            binding = (seat["camera_role"], preset)
            if binding in bindings:
                raise EditorError("duplicate_binding", 422)
            bindings.add(binding)
        # New geometry intentionally has no camera memory attached.
        if preset == 0 and seat["calibrated"]:
            raise EditorError("unassigned_calibration", 422)
    # Canonical serialization always contains both optional coordinates.
    return {**document, "seats": [{**seat, "row": seat.get("row"),
                                   "column": seat.get("column")} for seat in seats]}


def check_workspace_tree(path):
    """Reject existing links/special files. Not a hostile-filesystem sandbox."""
    path = Path(path).absolute()
    for item in [*reversed(path.parents), path]:
        if item.is_symlink():
            raise ValueError("Symlink ancestor is not allowed")
    if path.exists():
        for item in path.rglob("*"):
            mode = item.lstat().st_mode
            if stat.S_ISLNK(mode) or not (stat.S_ISDIR(mode) or stat.S_ISREG(mode)):
                raise ValueError("Only regular files and directories are allowed")


def preserve_snapshot(path, content):
    """Reserve exclusively; never follow or replace a competing snapshot."""
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    except FileExistsError:
        if not stat.S_ISREG(path.lstat().st_mode) or path.read_bytes() != content:
            raise EditorError("backup_mismatch", 500)
        return
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
    except OSError:
        # Preserve a failed reservation for inspection; it can never pass comparison.
        raise
    directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


class WebLayoutEditor:
    """One writer lease, stale-read checks and immutable pre-save snapshots.

    The runtime adapter must own an OS process lock for the entire lifetime.
    Phase 1 operates exclusively on a separate, synthetic workspace.
    """
    def __init__(self, workspace: Path, *, clock=time.monotonic, lease_seconds=90):
        self.path = workspace / "room_layout.json"
        self.backups = workspace / "history"
        self.clock = clock
        self.lease_seconds = lease_seconds
        self._mutex = threading.Lock()
        self._owner = None
        self._deadline = 0
        self._generation = None
        self._closed = False
        self._service = LayoutService(self.path, legacy_positions={})

    def initialize(self):
        if not self.path.exists():
            raw = {"schema_version": 1, "room_id": "editor-sandbox", "room_name": "Test hall",
                   "screen_width": 1200, "screen_height": 800, "seats": []}
            if not self._service.save(self._service._deserialize(raw)):
                raise EditorError("save_failed", 500)
        self.read("initial-check")

    def _current(self):
        # No automatic default recovery: a corrupt master must be surfaced.
        self._check_master()
        content = self.path.read_bytes()
        document = validate_document(json.loads(content))
        return document, hashlib.sha256(content).hexdigest()

    # Extension points; the sandbox keeps these defaults.
    def _check_master(self):
        check_workspace_tree(self.path.parent)

    def _publish_gate(self):
        return nullcontext()

    def _prepare(self, previous, document):
        return document

    def _before_publish(self, previous, document, revision):
        """Return (extra response fields, undo callable)."""
        return {}, lambda: None

    def close(self):
        """Wait for an in-flight save and refuse any later one."""
        with self._mutex:
            self._closed = True

    def _owns(self, session):
        return self._owner == session and self.clock() < self._deadline

    def read(self, session):
        with self._mutex:
            document, revision = self._current()
            active = self._owner is not None and self.clock() < self._deadline
            return {"document": document, "revision": revision,
                    "lease": "mine" if self._owns(session) else "busy" if active else "free"}

    def acquire(self, session):
        with self._mutex:
            if self._owner is not None and self.clock() < self._deadline and self._owner != session:
                raise EditorError("editor_busy", 423)
            self._owner = session
            self._generation = secrets.token_urlsafe(24)
            self._deadline = self.clock() + self.lease_seconds
            return {"lease": "mine", "generation": self._generation, "expires_in": self.lease_seconds}

    def renew(self, session, generation):
        with self._mutex:
            self._require(session, generation)
            self._deadline = self.clock() + self.lease_seconds
            return {"renewed": True}

    def _require(self, session, generation):
        if not self._owns(session) or not generation or generation != self._generation:
            raise EditorError("lease_required", 423)

    def release(self, session, generation):
        with self._mutex:
            if self._owns(session) and generation == self._generation:
                self._owner = None
                self._deadline = 0
            return {"released": True}

    def save(self, session, revision, document, generation):
        with self._mutex:
            if self._closed:
                raise EditorError("editor_closed", 503)
            self._require(session, generation)
            with self._publish_gate():
                previous, current = self._current()
                if not isinstance(revision, str) or not secrets.compare_digest(current, revision):
                    raise EditorError("revision_conflict")
                document = self._prepare(previous, validate_document(document))
                # Preserve exact previous bytes before publication. Never overwrite history.
                self.backups.mkdir(exist_ok=True)
                backup = self.backups / (current + ".json")
                preserve_snapshot(backup, self.path.read_bytes())
                layout = self._service._deserialize(document)
                extra, undo = self._before_publish(previous, document, current)
                published = False
                try:
                    published = self._service.save(layout)
                finally:
                    # Undo companions only when the master was really not replaced.
                    if not published and self._current()[1] == current:
                        undo()
                if not published:
                    raise EditorError("save_failed", 500)
                canonical, saved = self._current()
                self._deadline = self.clock() + self.lease_seconds
                return {**extra, "revision": saved, "backup": backup.name, "saved": True,
                        "document": canonical}
