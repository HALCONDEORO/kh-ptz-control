"""Editor server for the hall's real layout, started only on administrator request.

Loopback by default. A LAN address is served only when the installer provides
``<config_dir>/layout_editor.json`` with a private IPv4 address and a TLS
certificate. Never listens on all interfaces, installs a service or changes the
firewall. Always requires the administrator password.
"""
from __future__ import annotations

import argparse
import json
import os
import threading
from pathlib import Path

from application import layout_gate
from application.authentication import admin_secret_configured, verify_admin
from application.production_layout_editor import (
    SEAT_HEIGHT, SEAT_WIDTH, ProductionLayoutEditor,
)
from domain.preset import PLATFORM_PRESETS
from runtime.path_resolver import RuntimePathResolver
from runtime.web_layout_editor import BoundedEditorServer, make_handler
from runtime.web_layout_editor_lan import build_lan_server

SETTINGS_FILE = "layout_editor.json"
LOOPBACK_PORT = 8765
_INFO = {"production": True, "seat_width": SEAT_WIDTH, "seat_height": SEAT_HEIGHT,
         "reserved_presets": sorted(PLATFORM_PRESETS)}


def lan_settings(config_dir: Path) -> dict | None:
    path = Path(config_dir) / SETTINGS_FILE
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(data, dict)
            or set(data) != {"bind", "port", "certificate", "private_key"}
            or type(data["port"]) is not int or not 1024 <= data["port"] <= 65535
            or not all(isinstance(data[k], str) for k in ("bind", "certificate", "private_key"))):
        raise ValueError(f"Invalid {SETTINGS_FILE}")
    return data


class EditorHost:
    """Owns the server and the master until ``stop``."""

    def __init__(self, *, standalone: bool, port: int = LOOPBACK_PORT, authenticator=verify_admin):
        self.standalone = standalone
        self.port = port
        self.authenticator = authenticator
        self.url = None
        self._lock = self._server = self._editor = self._revision = None

    def start(self) -> str:
        if not admin_secret_configured():
            raise ValueError("No administrator password is configured")
        resolver = RuntimePathResolver()
        self._lock = layout_gate.try_lock(resolver.data_dir / layout_gate.SERVER_LOCK)
        if self._lock is None:
            raise ValueError("Another layout editor is already running")
        try:
            self._editor = ProductionLayoutEditor(resolver.data_dir, standalone=self.standalone)
            self._editor.initialize()
            self._revision = self._editor.read("host")["revision"]
            lan = lan_settings(resolver.config_dir)
            if lan:
                self._server, self.url = build_lan_server(
                    self._editor, address=lan["bind"], port=lan["port"],
                    certificate=lan["certificate"], private_key=lan["private_key"],
                    authenticator=self.authenticator, info=dict(_INFO, sandbox=self.standalone))
            else:
                self.url = f"http://127.0.0.1:{self.port}"
                self._server = BoundedEditorServer(("127.0.0.1", self.port), make_handler(
                    self._editor, self.url, authenticator=self.authenticator, info=dict(_INFO, sandbox=self.standalone)))
            threading.Thread(target=self._server.serve_forever, daemon=True,
                             name="LayoutEditor").start()
        except BaseException:
            self._release()
            raise
        return self.url

    def stop(self) -> bool:
        """Stop serving. Return True if the master changed while running."""
        if self._server is None:
            return False
        self._server.shutdown()
        self._editor.close()
        try:
            changed = self._editor.read("host")["revision"] != self._revision
        except Exception:  # noqa: BLE001 - unreadable master: let the app reload and report
            changed = True
        self._release()
        return changed

    def _release(self):
        if self._server is not None:
            self._server.server_close()
            self._server = None
        layout_gate.release(self._lock)
        self._lock = None


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        raise SystemExit("Run as the application user, not root")
    host = EditorHost(standalone=True)
    try:
        url = host.start()
    except (OSError, ValueError) as exc:
        raise SystemExit(f"Layout editor not started: {exc}") from None
    print(f"Hall layout editor (LIVE hall data): {url} | Ctrl+C to stop", flush=True)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
    finally:
        host.stop()


if __name__ == "__main__":
    main()
