# Copyright (c) 2026 MACD Adaptive Limited.
# Licensed under the MIT License. See LICENSE in the repository root.
"""What the Settings buttons call. Kept out of the widget so the widget stays testable."""
from __future__ import annotations

from typing import Tuple


def update_panel_callables():
    """Return (check, update) callables in the shape UpdatePanel expects.

    ``check`` looks for a newer published release and changes nothing.
    ``update`` runs the same cycle the timer runs: gate, verify, backup, deploy,
    health check, rollback on failure.
    """
    from application import autoupdate_cli as cli
    from application.autoupdate import summarise

    def check() -> Tuple[str, str]:
        current = cli.current_version()
        try:
            releases = cli.fetch_releases()
            from application.autoupdate import select_candidate
            candidate = select_candidate(
                releases, current=current,
                tag_is_ancestor_of_branch={r.tag: cli.fetch_ancestry(r.tag) for r in releases},
            )
        except Exception as exc:                        # noqa: BLE001
            return "error", f"Could not check for updates: {exc}"
        if candidate is None:
            return "up_to_date", f"Up to date ({current}). No newer published release."
        return "available", f"{candidate.tag} is available. You have {current}."

    def update() -> Tuple[str, str]:
        import tempfile
        from pathlib import Path
        outcome = None
        try:
            with tempfile.TemporaryDirectory(prefix="khptz-ui-update-") as workdir:
                outcome = cli.build_runner(Path(workdir)).run()
        except Exception as exc:                        # noqa: BLE001
            return "error", f"The update could not run: {exc}"
        status = outcome.status if outcome.status in (
            "updated", "up_to_date", "refused", "rolled_back", "rollback_failed") else "error"
        return status, summarise(outcome)

    return check, update
