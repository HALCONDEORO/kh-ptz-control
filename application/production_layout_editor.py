"""Layout transactions on the hall's real master. No camera access.

Same revision, lease and exact-copy rules as the sandbox, plus: publication is
refused during an operator session, the result must be usable by the operator
app, and seat names follow the stable seat identity.
"""
from __future__ import annotations

import json
import logging
import secrets
import stat
from contextlib import contextmanager
from pathlib import Path

from application import layout_gate
from application.layout_service import LayoutService
from application.web_layout_editor import (
    EditorError, WebLayoutEditor, preserve_snapshot, validate_document,
)
from core.json_io import save_json
from domain.preset import PLATFORM_PRESETS

logger = logging.getLogger(__name__)

# Size of the operator app's seat button (ui.widgets.GoButton).
SEAT_WIDTH = 71
SEAT_HEIGHT = 82
_PLATFORM_KEYS = frozenset(str(p) for p in PLATFORM_PRESETS)


class ProductionLayoutEditor(WebLayoutEditor):
    """``standalone`` is False only when the operator app itself hosts the editor."""

    def __init__(self, data_dir: Path, *, standalone: bool = True, **kwargs):
        data_dir = Path(data_dir)
        super().__init__(data_dir, **kwargs)
        self.data_dir = data_dir
        self.standalone = standalone
        self.backups = data_dir / "layout_history"
        self.names_path = data_dir / "seat_names.json"

    def initialize(self):
        if not self.path.exists():
            # Same default the operator app would generate on first start.
            LayoutService(self.path).load()
        self.read("initial-check")

    def _check_master(self):
        for path in (self.path, self.names_path):
            if path.is_symlink() or (path.exists() and not stat.S_ISREG(path.lstat().st_mode)):
                raise ValueError("Hall data must be regular files")

    @contextmanager
    def _publish_gate(self):
        held = []
        try:
            gates = [(layout_gate.SESSION_LOCK, "session_active")]
            if self.standalone:
                gates.append((layout_gate.APP_LOCK, "operator_app_running"))
            for name, code in gates:
                try:
                    fd = layout_gate.try_lock(self.data_dir / name)
                except OSError:
                    raise EditorError("lock_unavailable", 500) from None
                if fd is None:
                    raise EditorError(code, 423)
                held.append(fd)
            yield
        finally:
            for fd in held:
                layout_gate.release(fd)

    def _prepare(self, previous, document):
        """Reject what the operator app cannot use; never inherit calibration."""
        before = {seat["id"]: seat for seat in previous["seats"]}
        presets = set()
        for seat in document["seats"]:
            preset = seat["preset"]
            if preset in PLATFORM_PRESETS or seat["id"] in _PLATFORM_KEYS:
                raise EditorError("reserved_preset", 422)
            # The operator app finds a memory by preset alone, whatever the camera.
            if preset and preset in presets:
                raise EditorError("duplicate_preset", 422)
            presets.add(preset)
            old = before.get(seat["id"])
            if old is None or old["preset"] != preset:
                seat["calibrated"] = False
            if old is None or (old["x"], old["y"]) != (seat["x"], seat["y"]):
                if (seat["x"] > document["screen_width"] - SEAT_WIDTH
                        or seat["y"] > document["screen_height"] - SEAT_HEIGHT):
                    raise EditorError("outside_layout", 422)
        return validate_document(document)

    def _before_publish(self, previous, document, revision):
        if not self.names_path.exists():
            return {"released_names": []}, lambda: None
        try:
            raw = self.names_path.read_bytes()
            data = json.loads(raw)
            seats = data["seats"]
            if not isinstance(seats, dict):
                raise ValueError("seats must be an object")
        except (OSError, ValueError, KeyError, TypeError):
            raise EditorError("seat_names_unreadable", 500) from None
        kept, released = reconcile_names(seats, previous, document)
        if kept == seats:
            return {"released_names": []}, lambda: None
        self.backups.mkdir(exist_ok=True)
        copy = self.backups / f"{revision}.seat_names.{secrets.token_hex(4)}.json"
        preserve_snapshot(copy, raw)
        original = json.loads(raw)
        if not save_json(self.names_path, {**data, "seats": kept}):
            save_json(self.names_path, original, create_backup=False)
            raise EditorError("save_failed", 500)
        if released:
            logger.warning("Layout change unassigned %d seat name(s); copy: %s",
                           len(released), copy.name)

        def undo():
            save_json(self.names_path, original, create_backup=False)

        return {"released_names": released}, undo


def reconcile_names(names: dict, previous: dict, document: dict):
    """Move legacy preset keys to stable IDs; unassign names of removed seats.

    Idempotent. Platform keys are untouched. An unknown numeric key is kept
    unless the new layout would bind it to some unrelated seat.
    """
    old_ids = {seat["id"] for seat in previous["seats"]}
    by_preset = {}
    for seat in previous["seats"]:
        if seat["preset"]:
            by_preset.setdefault(str(seat["preset"]), []).append(seat["id"])
    new_ids = {seat["id"] for seat in document["seats"]}
    new_presets = {str(seat["preset"]) for seat in document["seats"] if seat["preset"]}
    kept, released = {}, []
    # Exact stable IDs first, so they win over an old numeric alias.
    for key in sorted(names, key=lambda k: k not in old_ids):
        name = names[key]
        if key in _PLATFORM_KEYS:
            kept[key] = name
            continue
        matches = by_preset.get(key, [])
        target = key if key in old_ids else matches[0] if len(matches) == 1 else None
        if target is None:
            if key in new_presets and key not in new_ids:
                released.append(name)
            else:
                kept[key] = name
        elif target in new_ids and target not in kept:
            kept[target] = name
        else:
            released.append(name)
    return kept, released
