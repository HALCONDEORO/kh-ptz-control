<p align="center">
  <img src="docs/screenshots/banner.png" alt="KH PTZ Control: dual-camera VISCA-over-IP operator" width="100%">
</p>

<p align="center">
  <a href="README.md">🇬🇧 English</a> ·
  <a href="docs/translations/README.es.md">🇪🇸 Español</a> ·
  <a href="docs/translations/README.pt.md">🇵🇹 Português</a> ·
  <a href="docs/translations/README.fr.md">🇫🇷 Français</a> ·
  <a href="docs/translations/README.de.md">🇩🇪 Deutsch</a> ·
  <a href="docs/translations/README.it.md">🇮🇹 Italiano</a>
</p>

# KH PTZ Control

[One-page install checklist](QUICKSTART.md) · [Project website](https://halcondeoro.github.io/kh-ptz-control/) · [Install](#install) · [Operator guide](docs/operate/OPERATOR_GUIDE.md) · [Troubleshooting](#camera-troubleshooting)

The live website follows the install, use and help path. Optional ATEM and
architecture details are folded after help. See [local preview and publication
notes](docs/build/PAGES.md).

Touchscreen control of VISCA-over-IP PTZ cameras on a Raspberry Pi. The operator
taps a seat on a visual auditorium layout to recall its saved framing, with
separate Platform and Comments camera roles and manual joystick, zoom, focus
and exposure controls.

Free and open-source (MIT). It is installed and validated on the
maintainer's own equipment (Raspberry Pi and two PTZ cameras). The screenshots in this
repository come from the built-in simulator, not from that installation. Automated tests
and a successful install do not replace validating both cameras, saved framing, STOP and
recovery on your own equipment. The original application code is
MIT-licensed. Required GUI dependencies and optional components have separate
licences; see [third-party notices](THIRD_PARTY_NOTICES.md) and the
[ATEM dependency gate](docs/build/ATEM_DEPENDENCY_DECISION.md) before sharing an installed
system or deploying ATEM support.

## Draw the room's layout

Six steps, each with the picture of the control to touch. Every picture is the
real editor on a scratch layout with invented seats; no venue's own data appears
in them.

### First, get the editor onto the appliance

The layout editor ships inside the application, so an appliance on an older
release needs the current one. One line on the appliance installs the newest
published release:

```bash
sudo systemctl stop khptz-control ; cd ~/khptz-1.2.4 && git fetch --tags origin && git checkout --detach "$(git tag -l 'v*' | sort -V | tail -1)" && sudo bash install_khptz_rpi.sh --wizard-user isl ; sudo systemctl start khptz-control
```

The two `;` are deliberate: the service is stopped first whatever happens, the
install is chained with `&&` so a failed checkout or install does not continue,
and the last command always starts the service again. An appliance that ends the
line stopped is worse than one that ends it on the old version.

If something goes wrong, put the previous version back:

```bash
sudo bash /opt/khptz/runtime/installer/rollback.sh
```

It reads the previous ref recorded at install time, takes a safety backup and
re-deploys that version. `--dry-run` shows what it would do; `--to v1.2.8` goes
back to a named tag. The full procedure is in
[Update and rollback](docs/install/UPDATE_ROLLBACK.md).

### The six steps

**1. Close the operator session, then open the editor.** Settings → Data tab →
the layout editor button, the green one marked 1 in the picture. The button
refuses while an operator session is open.

![Step 1: the layout editor button in the Data tab](docs/screenshots/guide-1-settings.png)

**2. Open the address it gives you.** In the browser on the appliance itself,
not from another computer on the network, and sign in with the administrator
password. The password is the one the setup wizard asked for.

![Step 2: the address to open, and where the administrator password goes](docs/screenshots/guide-2-address.png)

**3. Press Start editing.** Until you do, **+ Create block**, **+ Seat** and
**Delete selection** stay greyed out: the editor opens read-only and this button
takes the editing turn.

![Step 3: the Start editing button, with the seat tools still greyed out](docs/screenshots/guide-3-start.png)

**4. Add the seats.** **+ Seat** adds one; drag it where it goes, and set its
number and its camera memory on the right. Camera memory `0` means no camera
yet: the seat is drawn, but nothing frames it.

![Step 4: adding a seat, with its number and camera memory on the right](docs/screenshots/guide-4-add.png)

**5. Press Save layout.** Nothing is written to the room until you do.
**Cancel and leave** gives up the editing turn and discards what you have not
saved.

![Step 5: the Save layout button](docs/screenshots/guide-5-save.png)

**6. Close the editor window.** The application reloads the room and the seats
are on the operator screen.

![Step 6: the saved seats on the operator screen](docs/screenshots/guide-6-operator.png)

What the editor refuses to do, and where the layout is stored:
[Drawing the room layout](docs/operate/HALL_LAYOUT_EDITOR.md).

## Screenshots

All images below come from the built-in simulator (local loopback cameras), not from a
physical installation.

| Operator screen | Joystick moving | Settings |
| --- | --- | --- |
| ![Operator screen with seat map, camera power toggle and Comments to Home](docs/screenshots/03-panel.png) | ![Joystick held right, pan command shown](docs/screenshots/09-moving.png) | ![Camera configuration, Session tab](docs/screenshots/05-config.png) |

## Start here

| Your task | Read first | What to check |
| --- | --- | --- |
| Install a Raspberry Pi | [Installation guide](docs/install/INSTALL_RPI.md) | Desktop and X11 ready, readiness PASS, wizard, physical rehearsal |
| Operate the cameras | [Operator guide](docs/operate/OPERATOR_GUIDE.md) | Selected camera and session, CALL vs SET, STOP and physical fallback |
| Diagnose a problem | [Troubleshooting](#camera-troubleshooting) | Preserve logs and backups; stop the GUI before standalone diagnostics |
| Understand the code | [Architecture](docs/build/ARCHITECTURE.md) | Presentation, use cases, domain, adapters and runtime boundaries |

## What it does

- **Visual seat map.** Tap a numbered seat (or a platform position: chairman, lectern,
  reader) and the selected camera moves to the stored preset for that spot.
- **Two cameras.** A "Platform" camera and a "Comments" camera, selected on screen.
- **Presets per seat.** Call mode for live operation; Set mode to store or update the
  framing for any seat in seconds.
- **Camera power from the USER screen.** A compact pause/play toggle offers standby
  while a session is active and power-on while inactive, with the same confirmation
  dialog as startup. Standby is a software request, not a mains cut: confirm the
  physical cameras. STOP remains a separate action.
- **Editable Comments → Home.** A tap recalls the saved Home framing; holding the
  button for five seconds asks for confirmation and stores the current Comments
  framing in a dedicated preset slot in the camera's own memory. Installs that
  never save one keep the previous mechanical-home behaviour.
- **Session controls.** Meeting schedules and explicit session controls keep normal
  operation separate from setup and shutdown. Check the on-screen session state
  before using camera controls.
- **Operator login.** A simple on-screen password protects the controls; an admin role
  unlocks configuration.
- **ATEM integration (optional).** Camera status can follow the video switcher.
- **Simulation mode.** Fake/demo components support operator UI rehearsal without
  camera hardware; they do not validate a full Raspberry Pi installation.
- **Editable seat layout (test preview).** A native Qt editor and a loopback web
  editor sandbox adapt the seat plan to rooms with different layouts. They run
  from an explicit sandbox launcher with no production activation, no LAN exposure
  and no camera commands; see [the staged plan](docs/build/WEB_LAYOUT_EDITOR_PLAN.md).

![Current operator screen in local simulation, with the repository background and no personal names or device addresses](docs/site/operator.webp)

## Safety: STOP is always first

Cameras move; safety is not negotiable. The control path is built so that STOP always
wins:

- A STOP command **queues a pan/tilt stop and a zoom stop together with priority**;
  physical stopping then depends on the camera and the network.
- STOP commands travel in a **priority queue** that bypasses every pending movement.
- If the command queue is full, **new movement commands are dropped — never a STOP**.
- Closing the app or ending a session requests a stop for configured cameras;
  confirm the physical result and use the venue's fallback if the network fails.

## Operator screen

The screenshots were generated from the current application in an isolated local
USER-mode simulation on 25 November 2026, using the repository background and
loopback simulator cameras. They show the compact USER camera power toggle at the
top left and the Comments → Home button. The main STOP ALL button is visible only
in ADMIN. USER can open the quiet `?` below Admin Mode for offline guides and STOP
BOTH CAMERAS, without confirmation. Joystick-release stopping remains unchanged.
They contain no personal names or device addresses. Camera indicators come from the
simulator, so they show the simulator state, not the state of the installed system.

## What this project does not do

- Guarantee compatibility with every VISCA-over-IP camera or switcher model.
- Prove physical movement, saving or stopping from a green indicator or CI result.
- Store the camera's physical preset memory inside a seating-layout backup.
- Replace equipment rehearsal, a physical fallback or ATEM licence review.

## Requirements

- Raspberry Pi hardware with Raspberry Pi OS. Two software targets, both with
  physical validation required on the target equipment:
  - **Pi 4 or 5 / Bookworm (Debian 12) 64-bit Desktop with Python 3.11** - the installation
    target, rehearsed in a container. Bookworm boots to Wayland by default and the
    GUI requires X11: switch the session with `sudo raspi-config` -> Advanced
    Options -> Wayland -> X11 and reboot before installing. Do not use `--atem` or
    `--dev` on Bookworm (PEP 668 blocks `pip3` there).
  - **Pi 4 / Bullseye (Debian 11) 64-bit with Python 3.9.2** - the legacy baseline,
    still supported. Trixie is not validated.

  See [docs/install/INSTALL_RPI.md](docs/install/INSTALL_RPI.md) and
  [docs/install/RPI_RUNTIME_BASELINE.md](docs/install/RPI_RUNTIME_BASELINE.md).
- A touchscreen (the UI is designed for touch) and network access to the cameras.
- One or two VISCA-over-IP PTZ cameras (designed for common AV/PTZ heads; not yet
  universally validated across camera models).
- The system Python of the chosen target (3.11 on Bookworm, 3.9.2 on Bullseye;
  other versions are not supported targets) with PyQt5 (installed from `apt` on
  Raspberry Pi OS).

## Install

On a fresh Raspberry Pi OS Bookworm 64-bit Desktop system with an X11 session
(Bullseye remains the legacy baseline; see [Requirements](#requirements)):

### 1. Choose the reviewed build

Run from the Pi desktop as your normal user. Use the exact tag or full commit
SHA approved for this installation. Latest `main` is not an approved release.

```bash
git clone https://github.com/HALCONDEORO/kh-ptz-control.git khptz
cd khptz
read -r -p "Approved tag or full commit SHA: " APPROVED_REVISION &&
git checkout --detach "$APPROVED_REVISION" &&
git rev-parse HEAD &&
bash install_khptz_rpi.sh --guide
```

Stop if checkout fails or the displayed SHA is not the approved build.
Read the guide before proceeding.

### 2. Check readiness

Keep the same terminal open. `--wizard-user` names your existing desktop user,
not the service account created by the installer.

```bash
sudo bash install_khptz_rpi.sh --wizard-user "$USER" --check
```

If readiness fails, stop and follow its next step. CI passing is not physical
Pi validation.

### 3. Install only after PASS

```bash
sudo bash install_khptz_rpi.sh --wizard-user "$USER"
```

Exit 20 means configuration is still required; exit 30 means stop and inspect
the failure. Keep the installer output and never paste passwords into reports.

### 4. Complete setup

The installer creates the `khptz` service user, dependencies, systemd service
and autostart session. Follow its output: reboot and log into the desktop, or run
`khptz setup` there. The wizard collects room details, camera addresses and login settings. Follow the prompts; do not use a default password.

The full guide — prerequisites, validation, backup/restore, rollback and
troubleshooting — is [docs/install/INSTALL_RPI.md](docs/install/INSTALL_RPI.md).
New to the project? Follow the [installation checklist](docs/historical/INSTALL_TODAY_ES.md)
for equipment checks, installation and handover.

### Try it without cameras

From a disposable source checkout, run the new **console-only adapter rehearsal**:

```bash
python3 -m simulation.rehearsal
python3 -m simulation.rehearsal --json
```

It uses the existing in-memory FakeCamera adapters for Platform and Comments,
without PyQt, camera addresses, passwords or production configuration. It denies
socket operations in its process and exercises save/recall, stop and standby.
It is not the full operator GUI and does not prove physical motion, network STOP
delivery, hardware latency, camera compatibility or a Pi installation. See the
[one-page checklist and limits](QUICKSTART.md).

The older `adapters/sim_mode.py on` helper rewrites local camera configuration;
it is a different mechanism. Do not use it on a working installation.

## Camera operation and presets

1. Check the selected camera and session state before recalling a position. Keep
   one controller process connected to each camera. A second app, simulator,
   discovery tool or standalone network probe can displace a persistent VISCA
   connection on single-session camera models.
2. Use **CALL** to recall framing. Use **SET** only when you intend to overwrite
   the camera's saved position, with the required access and confirmation.
   Test each stored position outside a live meeting, with someone watching the
   physical result. See [CALL/SET](docs/build/CALL_SET_CONTRACT.md).
3. Treat a green connection indicator as transport information. Queue admission
   is not a physical motion confirmation. A timeout or failed save is not success;
   do not repeatedly press SET to make the indicator change.
4. In ADMIN mode, rehearse the red **STOP ALL** button below the camera controls and the close
   choices before live use. USER mode hides this button; offline Help (`?` below
   Admin Mode) offers STOP BOTH CAMERAS without confirmation. Opening Help sends
   no commands. Both routes attempt stopping, not physical confirmation; joystick release still
   requests a stop for the moved camera, not all cameras. Keep the physical
   fallback available without admin access. STOP ALL requests stops for configured cameras even
   without an active session; a failure notice means a camera may still be moving.
   Confirm the physical result. Safety Reset is a service contract, not a verified
   GUI control. Read the [safety contracts and limits](docs/operate/OPERATOR_GUIDE.md).
   Use the venue's physical fallback rather than assuming software STOP arrived.

VISCA presets are stored in camera memory. `chairman_presets.json` maps names to
personal preset slots; `room_layout.json` stores the seating layout. A backup of
these files does not copy the physical camera's preset memory. If a map is missing
or corrupt, preserve the data directory and backups before saving new positions:
reusing a slot can overwrite a person's previous framing.

## Optional ATEM integration

ATEM is optional. Operational buttons, panels and status stay hidden until the
configured switcher is connected and a valid program read has been verified.
Administrator Settings retains IP configuration and diagnostics so an unavailable
switcher can be configured. Missing ATEM support must leave PTZ control available.

Manual switching and automation have their own role and safety rules. Keep
automatic switching disabled until its safety review passes. PyATEMMax 1.0b9 is a
pinned prerelease technical baseline with GPL licence terms, not distribution
approval or a hardware compatibility guarantee. Review the
[dependency decision and release gates](docs/build/ATEM_DEPENDENCY_DECISION.md),
[third-party notices](THIRD_PARTY_NOTICES.md) and
[ATEM installation guide](docs/install/ATEM_INSTALLATION.md) before deployment.

## Update and rollback

Do this outside a live session, with a current backup and an approved target tag
or full commit SHA. Keep the original source checkout: `/opt/khptz` is a deployed
copy, not the place to run `git pull`.

1. Record `khptz version` and `khptz status`. Run `khptz backup`, check that it
   succeeded and retain the resulting ZIP outside the device before changing it.
   Backups can contain private site data; do not attach them to public issues.
2. Close the GUI cleanly. Stop the installed GUI unit: the system service or the
   desktop user's service, according to the installation mode. Do not start both.
3. In the source checkout, fetch and select the approved build, then use the
   [installation wrapper](docs/install/INSTALL_RPI.md#install-the-runtime-service).
   Preserve the desktop user and GUI mode. Do not update a live system with an
   unreviewed `main` checkout or repair permissions with recursive `chmod`/`chown`.
4. Before reopening the GUI, run `khptz verify-install`. With the GUI stopped,
   run `khptz doctor` and inspect its result. Then rehearse CALL, STOP and recovery
   on both cameras. A software check does not certify physical operation.

For a product install, preview the recorded rollback target first:

```bash
sudo bash /opt/khptz/runtime/installer/rollback.sh --dry-run
```

Only after checking the target, backup and downtime window:

```bash
sudo bash /opt/khptz/runtime/installer/rollback.sh
```

Rollback re-deploys code from the retained source checkout. It is not the same as
restoring a data backup. Use [Update and rollback](docs/install/UPDATE_ROLLBACK.md) for
explicit `--source` / `--to` targets and GUI-mode details. Do not restore an old
layout or reset the setup wizard merely to undo a code update.

## Camera troubleshooting

Start with the symptom, not a factory reset. Preserve the build SHA, time of the
failure and a short log excerpt. Redact site addresses, names and credentials
before sharing anything publicly.

| Symptom | Checks and next step |
|---|---|
| Camera 1 or 2 flickers between connected and disconnected | Check for another GUI/controller and verify the configured endpoint. Stop the session safely before opening new network probes. Check cable, switch port, camera power and whether the camera accepts only one TCP client. A green badge alone does not prove a completed command. |
| `Connection refused`, empty response or ACK without completion | Refused means the connection was rejected, not that the requested movement completed. Check the endpoint, camera listener and competing controllers. Keep the bytes and timestamps; do not loop reconnects or raise timeouts blindly. |
| A white seat grid or disappearing controls after tapping a seat | Preserve logs and note camera, session state, CALL/SET mode and action. Check for a Python traceback and a simultaneous camera-state change. Do not erase the layout, overwrite presets or run Repair as a guess. |
| GUI missing or dark after desktop login | Check which GUI service owns the window and whether the desktop session is X11. See the [dark-screen checklist](docs/install/INSTALL_RPI.md#the-gui-never-appears-after-login-dark-screen). Do not start a second GUI to cover a failed one. |
| Address or preset changes disappear after restart | Check whether the UI reported a save failure. Preserve `config.yaml`, any runtime camera override and preset mapping backups. Do not make `/etc/khptz` writable to bypass a failed save. |

A field response can contain a direct-IP ACK followed by an addressed completion,
for example `9041ff` + `a051ff`, or `9042ff` + `a052ff`. Preserve the complete byte
sequence, not just the ACK. These examples are not a rule that any two frames
prove success: address, command socket, terminal error and timeout still matter.
See [camera command results](docs/operate/CAMERA_COMMAND_RESULTS.md).

`khptz verify-install` checks installation state without hardware access.
By contrast, do not run `khptz cameras` or `khptz doctor` alongside a live GUI:
these standalone diagnostics can open additional camera connections. Stop the
GUI first and arrange a safe test window. A support bundle is sanitized, but
review it before sharing; see [support bundle scope](docs/install/SUPPORT_BUNDLE_CONTRACT.md).

For system GUI installations:

```bash
khptz version
khptz status
sudo systemctl status khptz-control.service --no-pager
journalctl -u khptz-control.service -n 100 --no-pager
```

For a session-owned GUI, run these as its desktop user instead:

```bash
systemctl --user status khptz-gui.service --no-pager
journalctl --user -u khptz-gui.service -n 100 --no-pager
```

Do not post raw logs without checking them for private information. For the
longer checklist, start at [installation troubleshooting](docs/install/INSTALL_RPI.md).

## Repository map

Keep application code separate from configuration and recorded site data:

| Path | Responsibility |
|---|---|
| `main.py`, `bootstrap.py` | Entry point and dependency wiring |
| `domain/`, `application/` | Models, validation and use cases |
| `ports/`, `adapters/` | Interfaces and their hardware/storage implementations |
| `ptz/visca/` | VISCA framing, parsing, workers and connection ownership |
| `core/` | Event handling, runtime state and supervision |
| `ui/` | PyQt windows, controls and layout rendering |
| `runtime/`, `install_khptz_rpi.sh` | CLI, deployment, systemd and installation checks |
| `config/` | Configuration schema and bundled templates, not live site data |
| `simulation/`, `tests/` | Simulated equipment and regression tests |
| `docs/` | Operator, installation, support and developer guides |

Product installs keep configuration in `/etc/khptz`, runtime data in
`/var/lib/khptz`, logs in `/var/log/khptz` and backups in `/var/backups/khptz`.
Do not move these into the source checkout. See the
[documentation index](docs/DOCS_INDEX.md), [architecture](docs/build/ARCHITECTURE.md) and
[runtime path contract](docs/build/RUNTIME_PATH_CONTRACT.md) before reorganizing code.

## Status

Installed and validated by the maintainer; development continues. Stop the GUI before
standalone camera diagnostics; do not run a second controller against live cameras.
Rehearse safely, validate the physical equipment, and record results in
`docs/historical/MVP_VALIDATION_REPORT.md`. Simulation is not physical validation. See
[docs/build/ROADMAP.md](docs/build/ROADMAP.md) for what comes next.

## Contributing

Issues and pull requests are welcome. Please read [AGENTS.md](AGENTS.md) and
[docs/DOCS_INDEX.md](docs/DOCS_INDEX.md) first, and keep the layered architecture
boundaries green (`pytest tests/architecture`).

## License

Original code: MIT, see [LICENSE](LICENSE). Installed dependencies keep their own
terms; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).


## Project website

The responsive English website lives at [`docs/index.html`](docs/index.html),
with static assets in `docs/site/`. It covers installation, operation, ATEM,
architecture and troubleshooting without external scripts or analytics.
See [the Pages guide](docs/build/PAGES.md) for local preview and the separate
administrator approval needed to publish it. This documentation change does not
activate GitHub Pages or change repository permissions.
