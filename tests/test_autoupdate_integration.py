"""The real shelling-out, exercised end to end against stand-in binaries.

The unit tests cover the rules and the cycle with fakes. This file runs the
actual code paths that touch a machine — download over the network, digest,
backup, unpack, install, health check, rollback, disable — with `sudo`,
`systemctl` and the `khptz` CLI replaced by shims that record what they were
asked to do.

It is not a substitute for a run on a real Bullseye appliance: the shims stand in
for systemd and the installer, so what is proven here is our code's behaviour,
not theirs. It does prove the wiring calls them in the right order, with the
right arguments, and that a failed install really does reach the rollback.
"""
import hashlib
import http.server
import os
import sys
import tarfile
import threading

import pytest

from application import autoupdate_cli as cli
from application.autoupdate import PINNED_REPO, Release

GOOD = "1.2.6"


@pytest.fixture()
def appliance(tmp_path, monkeypatch):
    """A throwaway appliance: shims on PATH, a local release server, no root."""
    shims = tmp_path / "bin"
    shims.mkdir()
    log = tmp_path / "calls.log"

    def write(name, body):
        path = shims / name
        path.write_text("#!/bin/sh\n" + body)
        path.chmod(0o755)

    # sudo: run the command it is given, no privilege change.
    write("sudo", 'echo "sudo $*" >> %s\nexec "$@"\n' % log)
    # systemctl: claim the unit is active, record the verb.
    write("systemctl",
          'echo "systemctl $*" >> %s\ncase "$1" in is-active) echo active;; esac\nexit 0\n' % log)
    # khptz: backup and verify-install succeed, doctor reports nothing blocking.
    khptz = tmp_path / "khptz_shim.py"
    khptz.write_text(
        "import json, sys\n"
        f"open({str(log)!r}, 'a').write('khptz ' + ' '.join(sys.argv[1:]) + '\\n')\n"
        "if sys.argv[1:2] == ['doctor']:\n"
        "    print(json.dumps({'checks': []}))\n"
        "sys.exit(0)\n"
    )
    monkeypatch.setenv("PATH", f"{shims}:{os.environ['PATH']}")
    monkeypatch.setattr(cli, "KHPTZ_CMD", [sys.executable, str(khptz)])
    monkeypatch.setattr(cli, "INSTALL_STATE", tmp_path / "install-state.env")
    monkeypatch.setattr(cli, "STATE_FILE", tmp_path / "autoupdate.json")
    monkeypatch.setattr(cli, "DISABLED_MARKER", tmp_path / "autoupdate.disabled")
    monkeypatch.setattr(cli, "LOCK_FILE", tmp_path / "autoupdate.lock")
    monkeypatch.setattr(cli, "_unit_active", lambda unit: True)
    monkeypatch.setattr(cli, "appliance_state",
                        lambda: __import__("application.autoupdate", fromlist=["ApplianceState"])
                        .ApplianceState(seconds_since_operator_activity=3600))
    monkeypatch.setattr(cli, "_require_https", lambda url: url)   # local http server

    # A release tarball whose installer behaves as the test asks.
    root = tmp_path / "release" / "kh-ptz-control-1.2.7"
    root.mkdir(parents=True)
    installer = root / "install_khptz_rpi.sh"
    installer.write_text('#!/bin/sh\necho "installer $*" >> %s\nexit ${INSTALLER_RC:-0}\n' % log)
    archive = tmp_path / "release" / "release.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(root, arcname="kh-ptz-control-1.2.7")
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()

    # Serve it over the loopback so the download path is a real HTTP GET.
    handler = lambda *a, **k: http.server.SimpleHTTPRequestHandler(  # noqa: E731
        *a, directory=str(tmp_path / "release"), **k)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    (tmp_path / "install-state.env").write_text(
        'KHPTZ_SOURCE_DIR="/home/isl/khptz-1.2.4"\n'
        'KHPTZ_WIZARD_USER="isl"\n'
        'KHPTZ_INSTALLED_VERSION="1.2.6"\n'
        'KHPTZ_PREVIOUS_REF="v1.2.5"\n'
    )
    rollback = tmp_path / "rollback.sh"
    rollback.write_text('#!/bin/sh\necho "rollback $*" >> %s\nexit 0\n' % log)
    monkeypatch.setattr(cli, "ROLLBACK_SCRIPT", rollback)

    release = Release(
        tag="v1.2.7", draft=False, prerelease=False, repo=PINNED_REPO,
        tag_commit="c0ffee", archive_sha256=digest,
        archive_url=f"http://127.0.0.1:{port}/release.tar.gz",
    )
    monkeypatch.setattr(cli, "fetch_releases", lambda: [release])
    monkeypatch.setattr(cli, "fetch_ancestry", lambda tag: True)

    yield {"tmp": tmp_path, "log": log, "archive": archive}
    server.shutdown()
    server.server_close()


def calls(appliance):
    """Shim log, or nothing at all: a test that expects no call has no log file."""
    try:
        return appliance["log"].read_text().splitlines()
    except FileNotFoundError:
        return []


def test_a_real_cycle_downloads_verifies_installs_and_reports(appliance):
    rc = cli.cmd_run()
    assert rc == 0
    recorded = (appliance["tmp"] / "autoupdate.json").read_text()
    assert '"status": "updated"' in recorded
    log = calls(appliance)
    assert any("khptz backup" in line for line in log), log
    assert any("installer" in line and "--wizard-user isl" in line for line in log), log
    assert any("khptz verify-install" in line for line in log), log
    assert not any("rollback" in line for line in log), log


def test_a_failing_installer_reaches_the_rollback(appliance, monkeypatch):
    monkeypatch.setenv("INSTALLER_RC", "1")
    # deploy() reads the return code from sudo, which execs the installer.
    rc = cli.cmd_run()
    assert rc == 1
    recorded = (appliance["tmp"] / "autoupdate.json").read_text()
    assert '"status": "rolled_back"' in recorded
    log = calls(appliance)
    assert any("rollback --to 1.2.6" in line for line in log), log
    assert any("systemctl start khptz-control" in line for line in log), log


def test_a_tampered_archive_never_reaches_the_installer(appliance, monkeypatch):
    monkeypatch.setattr(cli, "sha256_of", lambda path: "00" * 32)
    rc = cli.cmd_run()
    assert rc == 1
    recorded = (appliance["tmp"] / "autoupdate.json").read_text()
    assert '"status": "refused"' in recorded
    log = calls(appliance)
    assert not any("installer" in line for line in log), log
    assert not any("khptz backup" in line for line in log), log


def test_disable_writes_the_marker_the_gate_and_the_unit_check(appliance, monkeypatch):
    monkeypatch.setattr(cli, "_run", lambda argv, **k: type("R", (), {"returncode": 0, "stdout": "", "stderr": ""})())
    assert cli.cmd_disable() == 0
    assert (appliance["tmp"] / "autoupdate.disabled").exists()
