#!/usr/bin/env python3
# Copyright (c) 2026 MACD Adaptive Limited.
# Licensed under the MIT License. See LICENSE in the repository root.
"""Auto-update decisions for a product install.

This module decides; it never executes. Everything that would touch the system
(backup, install, restart, rollback) belongs to the caller, so the rules that
matter — which release is acceptable, whether it is safe to run now, and whether
a downloaded archive is the one that was published — stay pure and testable.

Trust model, in one paragraph: the appliance runs as root and executes code from
GitHub, so a release is accepted only when it comes from the pinned repository,
is published (not draft, not pre-release), its tag is a plain ``vX.Y.Z`` newer
than what is installed, its commit is the one GitHub reports for that tag *and*
is an ancestor of the pinned branch, and the archive's SHA-256 matches a digest
that came from the release itself. Anything else is refused, and a refused
release is reported, never "fixed" by trying the next one silently.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable, Optional, Sequence

#: Only this repository may supply an update. Changing it is a code change.
PINNED_REPO = "HALCONDEORO/kh-ptz-control"

#: Only this branch may contain the commit a tag points at.
PINNED_BRANCH = "main"

#: A tag is an update candidate only in this shape. No branches, no suffixes,
#: no pre-release markers: those are exactly the refs an attacker would use.
_TAG_RE = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")

#: The installed version comes from the VERSION file, which is written without
#: the leading "v". Only that spelling is accepted here.
_VERSION_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")

#: A session counts as "in use" for this long after the last operator activity.
QUIET_AFTER_ACTIVITY_S = 15 * 60


class Refused(Exception):
    """A release, or the moment, is not acceptable. Never retried in place."""


@dataclass(frozen=True)
class Version:
    major: int
    minor: int
    patch: int

    @classmethod
    def parse(cls, text: str) -> Optional["Version"]:
        """Parse an installed version: the VERSION file writes ``1.2.6``."""
        match = _VERSION_RE.match((text or "").strip())
        if not match:
            return None
        return cls(*(int(part) for part in match.groups()))

    @classmethod
    def parse_tag(cls, text: str) -> Optional["Version"]:
        """Parse a release tag: only ``vX.Y.Z``, never a branch or a suffix."""
        match = _TAG_RE.match((text or "").strip())
        if not match:
            return None
        return cls(*(int(part) for part in match.groups()))

    def __str__(self) -> str:
        return f"{self.major}.{self.minor}.{self.patch}"

    def __lt__(self, other: "Version") -> bool:
        return (self.major, self.minor, self.patch) < (other.major, other.minor, other.patch)


@dataclass(frozen=True)
class Release:
    """What the updater is allowed to look at. Extra API fields are ignored."""
    tag: str
    draft: bool
    prerelease: bool
    repo: str
    tag_commit: Optional[str]
    archive_sha256: Optional[str]
    archive_url: Optional[str]


@dataclass(frozen=True)
class Candidate:
    version: Version
    tag: str
    commit: str
    archive_sha256: str
    archive_url: str


def select_candidate(
    releases: Sequence[Release],
    *,
    current: str,
    tag_is_ancestor_of_branch: dict,
) -> Optional[Candidate]:
    """Return the single release this install may move to, or None.

    ``tag_is_ancestor_of_branch`` maps a tag to the answer GitHub gave for
    "is this tag's commit an ancestor of the pinned branch". A tag missing from
    the map, or answered False, is refused: an unreachable or unverifiable
    ancestry is not a yes.
    """
    current_version = Version.parse(current)
    if current_version is None:
        raise Refused(f"installed version {current!r} is not a plain vX.Y.Z")

    best: Optional[Candidate] = None
    for release in releases:
        if release.repo != PINNED_REPO:
            continue
        if release.draft or release.prerelease:
            continue
        version = Version.parse_tag(release.tag)
        if version is None or not (current_version < version):
            continue
        if not release.tag_commit:
            continue
        if tag_is_ancestor_of_branch.get(release.tag) is not True:
            continue
        if not (release.archive_sha256 and release.archive_url):
            continue
        if best is None or best.version < version:
            best = Candidate(
                version=version,
                tag=release.tag,
                commit=release.tag_commit,
                archive_sha256=release.archive_sha256.lower(),
                archive_url=release.archive_url,
            )
    return best


def verify_archive(actual_sha256: str, candidate: Candidate) -> None:
    """Refuse an archive that is not byte-for-byte the published one."""
    actual = (actual_sha256 or "").strip().lower()
    if not actual or actual != candidate.archive_sha256:
        raise Refused(
            f"{candidate.tag}: archive digest {actual or 'missing'} does not match the published digest"
        )


@dataclass(frozen=True)
class ApplianceState:
    """Everything the gate needs to know about the machine right now."""
    session_active: bool = False
    queued_commands: int = 0
    seconds_since_operator_activity: float = 0.0
    scheduled_session_now: bool = False
    doctor_blocking_failures: int = 0
    update_already_running: bool = False
    disabled_by_operator: bool = False
    free_disk_bytes: int = 2 * 1024 ** 3
    required_free_disk_bytes: int = 1 * 1024 ** 3


def gate(state: ApplianceState) -> None:
    """Raise Refused with a reason when now is not a safe moment to update.

    Order matters only for the message the operator sees first: the permanent
    reasons (switched off, already running) come before the transient ones.
    """
    if state.disabled_by_operator:
        raise Refused("auto-update is switched off on this appliance")
    if state.update_already_running:
        raise Refused("another update is already running")
    if state.session_active:
        raise Refused("a session is open")
    if state.queued_commands:
        raise Refused(f"{state.queued_commands} camera command(s) still queued")
    if state.scheduled_session_now:
        raise Refused("a scheduled session is due now")
    if state.doctor_blocking_failures:
        raise Refused(
            f"doctor reports {state.doctor_blocking_failures} blocking failure(s); fix those first"
        )
    if state.seconds_since_operator_activity < QUIET_AFTER_ACTIVITY_S:
        remaining = int(QUIET_AFTER_ACTIVITY_S - state.seconds_since_operator_activity)
        raise Refused(f"the appliance was in use {int(state.seconds_since_operator_activity)}s ago; wait {remaining}s")
    if state.free_disk_bytes < state.required_free_disk_bytes:
        raise Refused("not enough free disk for the backup and the new tree")


@dataclass
class UpdateOutcome:
    """What happened, in the order it happened, for the journal and the report."""
    status: str
    candidate: Optional[Candidate] = None
    previous_version: str = ""
    rolled_back: bool = False
    reasons: list = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "status": self.status,
            "from": self.previous_version,
            "to": self.candidate.tag if self.candidate else None,
            "rolled_back": self.rolled_back,
            "reasons": list(self.reasons),
        }


def summarise(outcome: UpdateOutcome) -> str:
    """One line an operator can read in `khptz autoupdate status`."""
    if outcome.status == "up_to_date":
        return f"up to date ({outcome.previous_version})"
    if outcome.status == "refused":
        return "not now: " + "; ".join(outcome.reasons)
    if outcome.status == "updated":
        return f"updated {outcome.previous_version} -> {outcome.candidate.tag}"
    if outcome.status == "rolled_back":
        return (
            f"{outcome.candidate.tag} failed its health check; rolled back to "
            f"{outcome.previous_version}"
        )
    return outcome.status
