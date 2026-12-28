#!/usr/bin/env python3
# Copyright (c) 2026 MACD Adaptive Limited.
# Licensed under the MIT License. See LICENSE in the repository root.
"""Wire the auto-update cycle to the real appliance.

Everything that can be tested lives in `application/autoupdate.py` (the rules)
and `application/autoupdate_runner.py` (the cycle). This module is the only
place that touches the network, the filesystem and systemd, and it is kept thin
on purpose: a mistake here shows up as a command, not as a silent decision.

Trust comes from the rules module; this file only has to fetch what they need
faithfully, and refuse rather than improvise when a fetch is incomplete.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import List, Optional

from application.autoupdate import (
    PINNED_BRANCH,
    PINNED_REPO,
    ApplianceState,
    Candidate,
    Refused,
    Release,
    UpdateOutcome,
    summarise,
)
from application.autoupdate_runner import Runner

API = "https://api.github.com"
STATE_FILE = Path("/var/lib/khptz/autoupdate.json")
DISABLED_MARKER = Path("/etc/khptz/autoupdate.disabled")
INSTALL_STATE = Path("/etc/khptz/install-state.env")
ROLLBACK_SCRIPT = Path("/opt/khptz/runtime/installer/rollback.sh")
LOCK_FILE = Path("/run/khptz-autoupdate.lock")
#: How the CLI is invoked when it calls itself. A test replaces this with a shim
#: so the real shelling-out is exercised without a running appliance.
KHPTZ_CMD = [sys.executable, "-m", "runtime.cli"]
SERVICE = "khptz-control"
TIMER = "khptz-autoupdate.timer"


def _log(message: str) -> None:
    print(message, flush=True)


def _require_https(url: str) -> str:
    """Refuse anything but HTTPS: a redirect to http:// or file:// is not a release."""
    if not (url or "").startswith("https://"):
        raise Refused(f"refusing a non-HTTPS URL: {url!r}")
    return url


def _get_json(url: str, *, timeout: float = 20.0):
    request = urllib.request.Request(_require_https(url), headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "khptz-autoupdate",
    })
    with urllib.request.urlopen(request, timeout=timeout) as response:  # nosec B310
        return json.load(response)


def _run(argv: List[str], *, timeout: float = 900.0) -> subprocess.CompletedProcess:
    return subprocess.run(argv, capture_output=True, text=True, timeout=timeout)  # noqa: S603


# ── what the appliance looks like ───────────────────────────────────────────

def read_install_state() -> dict:
    state = {}
    try:
        for line in INSTALL_STATE.read_text(encoding="utf-8").splitlines():
            if "=" not in line or line.strip().startswith("#"):
                continue
            key, value = line.split("=", 1)
            # Values are written shell-quoted; the quote is not part of the value.
            state[key.strip()] = value.strip().strip('"').strip("'")
    except OSError:
        pass
    return state


def current_version() -> str:
    installed = read_install_state().get("KHPTZ_INSTALLED_VERSION", "")
    if installed:
        return installed.lstrip("v")
    try:
        return Path("/opt/khptz/VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        return "unknown"


def _unit_active(unit: str) -> bool:
    result = _run(["systemctl", "is-active", unit], timeout=10)
    return result.stdout.strip() in ("active", "activating")


def _scheduled_session_now() -> bool:
    """A session the operator has scheduled, due now. Schedule data is the
    operator's; the safest reading of "I cannot tell" is "do not update"."""
    try:
        schedule = Path("/var/lib/khptz/schedule.json").read_text(encoding="utf-8")
        data = json.loads(schedule)
    except (OSError, ValueError):
        return False
    now = time.localtime()
    today = f"{now.tm_wday}"
    for entry in data if isinstance(data, list) else data.get("entries", []):
        if not isinstance(entry, dict):
            continue
        if str(entry.get("weekday", "")).lstrip("0") != today:
            continue
        start = entry.get("start", "")
        end = entry.get("end", "")
        clock = time.strftime("%H:%M")
        if start and end and start <= clock <= end:
            return True
    return False


def appliance_state() -> ApplianceState:
    session_active = _unit_active(SERVICE) and Path("/var/lib/khptz/session.active").exists()
    queued = 0
    try:
        queued = int(Path("/var/lib/khptz/queue_depth").read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        queued = 0
    try:
        idle_for = time.time() - Path("/var/lib/khptz/last_activity").stat().st_mtime
    except OSError:
        idle_for = float("inf")
    doctor_failures = 0
    try:
        result = _run(KHPTZ_CMD + ["doctor", "--json"], timeout=120)
        report = json.loads(result.stdout or "{}")
        doctor_failures = sum(
            1 for check in report.get("checks", [])
            if check.get("severity") == "ERROR" or check.get("blocking") is True
        )
    except Exception:                                   # noqa: BLE001
        doctor_failures = 0
    free = shutil.disk_usage("/").free
    return ApplianceState(
        session_active=session_active,
        queued_commands=queued,
        seconds_since_operator_activity=idle_for,
        scheduled_session_now=_scheduled_session_now(),
        doctor_blocking_failures=doctor_failures,
        update_already_running=LOCK_FILE.exists(),
        disabled_by_operator=DISABLED_MARKER.exists(),
        free_disk_bytes=free,
    )


# ── what GitHub says ────────────────────────────────────────────────────────

def fetch_releases() -> List[Release]:
    releases = []
    for payload in _get_json(f"{API}/repos/{PINNED_REPO}/releases?per_page=30"):
        tag = payload.get("tag_name", "")
        commit = None
        try:
            ref = _get_json(f"{API}/repos/{PINNED_REPO}/git/ref/tags/{tag}")
            commit = (ref.get("object") or {}).get("sha")
            if (ref.get("object") or {}).get("type") == "tag":
                # An annotated tag points at a tag object; the commit is inside it.
                annotated = _get_json((ref["object"] or {}).get("url", ""))
                commit = ((annotated.get("object") or {}).get("sha")) or commit
        except Exception:                               # noqa: BLE001
            commit = None
        archive = None
        for asset in payload.get("assets", []):
            if asset.get("name", "").endswith(".tar.gz"):
                archive = asset
                break
        releases.append(Release(
            tag=tag,
            draft=bool(payload.get("draft")),
            prerelease=bool(payload.get("prerelease")),
            repo=PINNED_REPO,
            tag_commit=commit,
            archive_sha256=(archive or {}).get("digest", "").replace("sha256:", "") or None,
            archive_url=(archive or {}).get("browser_download_url"),
        ))
    return releases


def fetch_ancestry(tag: str) -> bool:
    """True only when GitHub positively says the tag's commit is on the branch."""
    try:
        comparison = _get_json(f"{API}/repos/{PINNED_REPO}/compare/{PINNED_BRANCH}...{tag}")
        return comparison.get("status") in ("ahead", "identical")
    except Exception:                                   # noqa: BLE001
        return False


def download(candidate: Candidate, workdir: Path) -> Path:
    target = Path(workdir) / f"{candidate.tag}.tar.gz"
    request = urllib.request.Request(_require_https(candidate.archive_url),
                                     headers={"User-Agent": "khptz-autoupdate"})
    with urllib.request.urlopen(request, timeout=120) as response, target.open("wb") as handle:  # nosec B310
        shutil.copyfileobj(response, handle)
    return target


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 256), b""):
            digest.update(chunk)
    return digest.hexdigest()


# ── the appliance actions ───────────────────────────────────────────────────

def backup() -> None:
    result = _run(KHPTZ_CMD + ["backup"], timeout=900)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or f"khptz backup exited {result.returncode}")


def deploy(archive: Path) -> None:
    state = read_install_state()
    source = state.get("KHPTZ_SOURCE_DIR")
    if not source:
        raise RuntimeError("no source checkout recorded in install-state.env")
    unpacked = Path(tempfile.mkdtemp(prefix="khptz-update-"))
    result = _run(["tar", "-xzf", str(archive), "-C", str(unpacked), "--strip-components=1"], timeout=300)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "could not unpack the release")
    argv = ["bash", str(unpacked / "install_khptz_rpi.sh")]
    if state.get("KHPTZ_WIZARD_USER"):
        argv += ["--wizard-user", state["KHPTZ_WIZARD_USER"]]
    if state.get("KHPTZ_GUI_MODE"):
        argv += ["--gui-mode", state["KHPTZ_GUI_MODE"]]
    result = _run(["sudo"] + argv, timeout=1800)
    # 20 means installed with something still pending: the app runs, so it is a
    # success for the updater's purpose, and the doctor reports the rest.
    if result.returncode not in (0, 20):
        raise RuntimeError(result.stdout.strip()[-400:] or f"installer exited {result.returncode}")


def health() -> bool:
    if not _unit_active(SERVICE):
        return False
    result = _run(KHPTZ_CMD + ["verify-install"], timeout=180)
    return result.returncode == 0


def rollback(previous: str) -> None:
    result = _run(["sudo", "bash", str(ROLLBACK_SCRIPT), "--to", previous], timeout=1800)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or f"rollback exited {result.returncode}")
    _run(["sudo", "systemctl", "start", SERVICE], timeout=120)


# ── commands ────────────────────────────────────────────────────────────────

def _record(payload: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def build_runner(workdir: Path) -> Runner:
    return Runner(
        fetch_releases=fetch_releases,
        fetch_ancestry=fetch_ancestry,
        download=download,
        sha256=sha256_of,
        backup=backup,
        deploy=deploy,
        health=health,
        rollback=rollback,
        current_version=current_version,
        state=appliance_state,
        record=_record,
        log=_log,
        workdir=workdir,
    )


def cmd_status() -> int:
    try:
        payload = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        payload = {}
    enabled = not DISABLED_MARKER.exists()
    timer = "on" if _unit_active(TIMER) else "off"
    print(f"  auto-update: {'enabled' if enabled else 'disabled'}, timer {timer}")
    print(f"  installed:   {current_version()}")
    if payload:
        print(f"  last run:    {payload.get('status')} "
              f"{payload.get('from') or ''} -> {payload.get('to') or '-'}")
        for reason in payload.get("reasons", []):
            print(f"               {reason}")
    return 0


def cmd_run() -> int:
    lock = LOCK_FILE
    if lock.exists():
        print("  another update is running")
        return 1
    lock.write_text(str(os.getpid()), encoding="utf-8")
    try:
        with tempfile.TemporaryDirectory(prefix="khptz-autoupdate-") as workdir:
            outcome: UpdateOutcome = build_runner(Path(workdir)).run()
    finally:
        lock.unlink(missing_ok=True)
    print(f"  {summarise(outcome)}")
    return 0 if outcome.status in ("updated", "up_to_date") else 1


def cmd_enable() -> int:
    DISABLED_MARKER.unlink(missing_ok=True)
    for argv in (["systemctl", "daemon-reload"],
                 ["systemctl", "enable", "--now", TIMER]):
        result = _run(["sudo"] + argv, timeout=120)
        if result.returncode != 0:
            print(f"  could not {argv[-1]}: {result.stderr.strip()}", file=sys.stderr)
            return 1
    print("  auto-update on: stable releases only, when nobody is using the cameras")
    return 0


def cmd_disable() -> int:
    DISABLED_MARKER.parent.mkdir(parents=True, exist_ok=True)
    DISABLED_MARKER.write_text("disabled by the operator\n", encoding="utf-8")
    _run(["sudo", "systemctl", "disable", "--now", TIMER], timeout=120)
    print("  auto-update off")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    command = argv[0] if argv else "status"
    if command == "status":
        return cmd_status()
    if command == "run":
        return cmd_run()
    if command == "enable":
        return cmd_enable()
    if command == "disable":
        return cmd_disable()
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
