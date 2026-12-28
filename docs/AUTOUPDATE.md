# Auto-update

How a product install updates itself from a published release, and what stops it
from doing something worse than staying on the version it has.

Status: the decision layer is implemented and tested (`application/autoupdate.py`,
`tests/test_autoupdate.py`). The execution layer — downloading, re-deploying,
health-checking, rolling back — is the next step and is not in this tree yet.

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

## Activation and off switch

One line, run once on the appliance:

```bash
sudo khptz autoupdate enable
```

It installs a systemd timer (daily, quiet hours) and leaves a marker file. Off:

```bash
sudo khptz autoupdate disable
```

`disable` removes the timer and writes the marker the gate checks first, so a
stale timer cannot resurrect updates after the operator has said stop.

## What this deliberately does not do

- It does not update across major versions automatically (a major bump is a
  decision, not a maintenance task).
- It does not fetch from a branch, ever, including `main`.
- It does not retry a refused release, and it does not treat a failed check as
  permission to try something else.
- It does not touch `/etc/khptz` or `/var/lib/khptz`.
