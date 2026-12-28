# Auto-update

How a product install updates itself from a published release, and what stops it
from doing something worse than staying on the version it has.

Status: implemented. The operator updates from **Settings → Updates**, with two
buttons. The daily automatic update exists as an option and is **off by
default**; the button works whether or not it is on.

The rules live in `application/autoupdate.py`, the cycle in
`application/autoupdate_runner.py`, the appliance wiring in
`application/autoupdate_cli.py`, the panel in `ui/autoupdate_panel.py` with its
wiring in `application/autoupdate_panel_wiring.py`, and the units in
`runtime/systemd/khptz-autoupdate.{service,timer}`. 67 tests cover the rules,
the cycle and the panel, including a failed install, a failed health check and a
failed rollback.

## Trust model

The updater runs as root and executes code that arrives over the network. Every
one of these must hold before a byte is executed:

1. **Pinned repository.** `HALCONDEORO/kh-ptz-control`, in code, not in config.
   A release from anywhere else is ignored.
2. **Published stable release only.** Not a draft, not a pre-release.
3. **Plain tag.** `vX.Y.Z`, parsed strictly. `v1.3.0-rc1`, `1.3.0`, a branch name
   or anything with a suffix is refused: those are the shapes an attacker would
   use to get unvetted code past a "newer version" check.
4. **Ancestry.** GitHub must report the tag's commit as the tag's commit *and*
   as an ancestor of `main`. An unverifiable ancestry counts as a no.
5. **Digest.** The archive must match the SHA-256 published with the release.
   The download is verified before it is unpacked, and the verified archive is
   what gets deployed — never a `git checkout`, never a branch.
6. **Strictly newer.** Equal or older versions are not "reinstalled".

A refused release is reported once and left alone. The updater never walks on to
the next candidate because the newest one failed a check.

## When it may run

`gate()` refuses unless all of the following are true:

- auto-update has not been switched off by the operator;
- no other update is running (lock file);
- no session is open;
- no camera command is still queued;
- no scheduled session is due;
- the doctor reports no blocking failures;
- the appliance has been idle for at least 15 minutes;
- there is room on disk for the backup plus the new tree.

Each refusal carries the reason in words, so `khptz autoupdate status` can say
"not now: a session is open" rather than an exit code.

## Intended cycle

1. `check` — read releases from the pinned repository, build the candidate list,
   select at most one, write it to the state file.
2. `run` — re-evaluate the gate immediately before acting (the check may be
   minutes old), then:
   - download the archive to a temporary directory and verify its digest;
   - `khptz backup` (the manifest-based backup used everywhere else) and abort
     if it fails;
   - stop the service, unpack the verified archive, run the installer from the
     unpacked tree with the flags recorded in `/etc/khptz/install-state.env`
     (wizard user, GUI mode), so provisioning and configuration are untouched;
   - health check: the unit is active, `khptz verify-install` passes, and the
     doctor reports no blocking failure;
   - on any health-check failure: `rollback.sh --to <previous ref>`, restart,
     and record the outcome as `rolled_back`. The appliance ends the cycle on a
     working version, not on the floor.
3. Record the outcome as JSON (status, from, to, rolled_back, reasons) and log
   it to the journal.

## Updating from Settings

The configuration dialog has an **Updates** section: the installed version, a
*Check for updates* button, and an *Update now* button that stays disabled until
a check has found a newer published release.

- *Check for updates* only reads the published releases. It downloads nothing
  and installs nothing.
- *Update now* runs the same cycle as the timer: gate, download, digest, backup,
  install, health check, rollback if the health check fails. It re-evaluates the
  gate at the moment of the press, so pressing it during a session is refused
  with the reason instead of interrupting the meeting.
- The result is shown in the panel in words: up to date, a newer version
  available, updated, rolled back, refused (with the reason), or an error.

Neither button needs the timer, and neither needs any of the lines below.

## Installing the version that carries the updater

One line, run once on the appliance. It installs the newest published release,
which is the one that carries the updater and the button. It leaves the daily
timer **off**:

```bash
sudo systemctl stop khptz-control ; cd ~/khptz-1.2.4 && git fetch --tags origin && git checkout --detach "$(git tag -l 'v*' | sort -V | tail -1)" && sudo bash install_khptz_rpi.sh --wizard-user isl ; sudo systemctl start khptz-control
```

The two `;` are deliberate. The service is stopped first whatever happens, the
install is chained with `&&` so a failed checkout or install does not continue,
and the last command always starts the service again. An appliance that ends the
line stopped is worse than one that ends it on the old version.

It prints `Version X.Y.Z (commit …)` from the installer. Updates are then in
Settings, on demand, and nothing runs by itself.

## Turning the daily timer on (optional)

Only for an appliance nobody presses buttons on. This is the one line that
switches the automatic update on:

```bash
cd /opt/khptz && sudo python3 -m application.autoupdate_cli enable
```

It prints `auto-update on: stable releases only, when nobody is using the
cameras`. From then on the timer fires once a day at 03:30 (with up to 30
minutes of jitter, and once at the next boot if the appliance was off) and the
gate decides whether that particular night is safe. A meeting does not trip the
gate by itself; an open session, a queued command, a session that is due, a
blocking doctor failure or less than 15 minutes of quiet does.

Off again, for good:

```bash
cd /opt/khptz && sudo python3 -m application.autoupdate_cli disable
```

`disable` removes the timer and writes `/etc/khptz/autoupdate.disabled`, which
the gate checks first and the unit refuses to start without, so a stale timer
cannot resurrect updates after the operator has said stop.

To see what it did last, and what it would do now:

```bash
cd /opt/khptz && sudo python3 -m application.autoupdate_cli status
```

## What this deliberately does not do

- It does not update across major versions automatically (a major bump is a
  decision, not a maintenance task).
- It does not fetch from a branch, ever, including `main`.
- It does not retry a refused release, and it does not treat a failed check as
  permission to try something else.
- It does not touch `/etc/khptz` or `/var/lib/khptz`.
