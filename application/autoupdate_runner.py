#!/usr/bin/env python3
# Copyright (c) 2026 MACD Adaptive Limited.
# Licensed under the MIT License. See LICENSE in the repository root.
"""Auto-update execution: the cycle, with every side effect injected.

Nothing here touches the machine. Downloading, backing up, deploying, checking
health and rolling back all arrive as callables, so the whole cycle — including
the two ways it can fail — runs in tests against fakes, on a machine with no
camera, no installer and no network.

The rule the cycle encodes: it may end on the old version, it may end on the new
one, but it never ends on neither. Every failure after the deploy starts is
followed by a rollback, and a rollback that itself fails is reported as
`rollback_failed` rather than being swallowed.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, List, Optional

from application.autoupdate import (
    ApplianceState,
    Candidate,
    Refused,
    Release,
    UpdateOutcome,
    gate,
    select_candidate,
    verify_archive,
)


@dataclass
class Runner:
    """The cycle, with its world supplied from outside."""

    fetch_releases: Callable[[], List[Release]]
    fetch_ancestry: Callable[[str], bool]
    download: Callable[[Candidate, Path], Path]
    sha256: Callable[[Path], str]
    backup: Callable[[], None]
    deploy: Callable[[Path], None]
    health: Callable[[], bool]
    rollback: Callable[[str], None]
    current_version: Callable[[], str]
    state: Callable[[], ApplianceState]
    record: Callable[[dict], None]
    log: Callable[[str], None]
    workdir: Path

    def run(self) -> UpdateOutcome:
        previous = self.current_version()
        outcome = UpdateOutcome(status="refused", previous_version=previous)

        # 1. The moment. Checked immediately before acting, not at check time.
        try:
            gate(self.state())
        except Refused as exc:
            outcome.reasons.append(str(exc))
            self._finish(outcome)
            return outcome

        # 2. The release.
        try:
            releases = self.fetch_releases()
            candidate = select_candidate(
                releases,
                current=previous,
                tag_is_ancestor_of_branch={
                    release.tag: self.fetch_ancestry(release.tag) for release in releases
                },
            )
        except Refused as exc:
            outcome.reasons.append(str(exc))
            self._finish(outcome)
            return outcome

        if candidate is None:
            outcome.status = "up_to_date"
            self._finish(outcome)
            return outcome
        outcome.candidate = candidate

        # 3. The bytes. Verified before anything is unpacked or executed.
        try:
            archive = self.download(candidate, self.workdir)
            verify_archive(self.sha256(archive), candidate)
        except Refused as exc:
            outcome.reasons.append(str(exc))
            self._finish(outcome)
            return outcome
        except Exception as exc:                      # noqa: BLE001 — network, disk
            outcome.reasons.append(f"download failed: {exc}")
            self._finish(outcome)
            return outcome

        # 4. The backup. If it cannot be taken, nothing else happens.
        try:
            self.backup()
        except Exception as exc:                      # noqa: BLE001
            outcome.reasons.append(f"backup failed, nothing changed: {exc}")
            self._finish(outcome)
            return outcome

        # 5. The deploy, and from here every failure ends in a rollback.
        try:
            self.deploy(archive)
        except Exception as exc:                      # noqa: BLE001
            outcome.reasons.append(f"install failed: {exc}")
            return self._rollback(outcome, previous)

        try:
            healthy = self.health()
        except Exception as exc:                      # noqa: BLE001
            outcome.reasons.append(f"health check raised: {exc}")
            healthy = False
        if not healthy:
            outcome.reasons.append("health check failed after the update")
            return self._rollback(outcome, previous)

        outcome.status = "updated"
        self._finish(outcome)
        return outcome

    def _rollback(self, outcome: UpdateOutcome, previous: str) -> UpdateOutcome:
        try:
            self.rollback(previous)
        except Exception as exc:                      # noqa: BLE001
            outcome.status = "rollback_failed"
            outcome.reasons.append(f"rollback failed: {exc}")
            self._finish(outcome)
            return outcome
        outcome.status = "rolled_back"
        outcome.rolled_back = True
        self._finish(outcome)
        return outcome

    def _finish(self, outcome: UpdateOutcome) -> None:
        try:
            self.record(outcome.as_dict())
        except Exception as exc:                      # noqa: BLE001
            self.log(f"could not record the outcome: {exc}")
        self.log(
            f"autoupdate: {outcome.status} "
            f"from={outcome.previous_version} "
            f"to={outcome.candidate.tag if outcome.candidate else '-'} "
            f"reasons={'; '.join(outcome.reasons) or '-'}"
        )


def rollback_target(installed_ref: str, previous_ref: Optional[str]) -> str:
    """The ref a failed update returns to.

    A missing previous ref is not a reason to guess: the caller gets a Refused
    and the appliance stays as it is.
    """
    target = (previous_ref or "").strip()
    if not target:
        raise Refused("no previous ref recorded; refusing to update without a way back")
    if target == installed_ref:
        raise Refused("previous ref equals the installed one; there is nothing to roll back to")
    return target
