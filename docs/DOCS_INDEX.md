# Documentation index

Start here. This page is the front door: pick the lane that matches what you are
doing, and read only what that lane points at.

There are 76 other documents in `docs/`. Most of them are internal: contracts,
policies, plans and validation records. If you are installing or running an
appliance, lanes 1 and 2 are the whole of what you need. Lane 3 exists so the
internal material stays findable without standing in anyone's way.

---

## Lane 1: installing and handing over

Read in this order. The first three are enough to get an appliance running.

| Document | Use it for |
|---|---|
| [What this is, for a Kingdom Hall](install/FOR_KINGDOM_HALLS.md) | The product in one page, and what a hall needs to run it. |
| [Installation guide](install/INSTALL_RPI.md) | The end-to-end install: prerequisites, installer, systemd, validation, troubleshooting, manual fallback and handover. |
| [Instalación en Raspberry Pi (ES)](install/INSTALL_RPI_ES.md) | Lista de trabajo y entrega, en español. |
| [Instalar con calma](install/INSTALL_HUMANO.md) | The same install as a calm sequence, one step at a time, for a first supervised deployment. |
| [Antes de tocar la Pi](install/SITE_PREFLIGHT_ES.md) | What to check at the site before you start. |
| [Guided install](install/GUIDED_INSTALL.md) | One-next-step install guidance on the appliance itself. |
| [Golden image](install/RPI_GOLDEN_IMAGE.md) | Preparing and provisioning a fresh Pi from a golden image. |
| [Runtime baseline](install/RPI_RUNTIME_BASELINE.md) | Supported hardware, OS, Python and dependencies. |
| [Security baseline](install/RPI_SECURITY_BASELINE.md) | Optional firewall, SSH and recovery baseline for appliance mode. |
| [Setup wizard](install/SETUP_WIZARD.md) | First-run touchscreen wizard, repair mode and the privileged provisioning channel. |
| [Update and rollback](install/UPDATE_ROLLBACK.md) | Updating and rolling back on a customer appliance. |
| [Auto-update](install/AUTOUPDATE.md) | The Settings button, and the optional daily timer that is off by default. |
| [Backup and restore contract](install/BACKUP_RESTORE_CONTRACT.md) | Backup ZIP layout, manifest, restore dry-run and allowed paths. |
| [Support bundle](install/SUPPORT_BUNDLE_CONTRACT.md) | What a support bundle contains and what it redacts. |
| [Network architecture](install/NETWORK_ARCHITECTURE.md) | Recommended AV VLAN design for a customer site. |
| [AV device hardening](install/AV_DEVICE_HARDENING_CHECKLIST.md) | Camera, ATEM, switch and router hardening checklist. |
| [Camera compatibility](install/PTZ_CAMERA_COMPATIBILITY.md) | Which VISCA-over-IP cameras are validated, and how they answer. |
| [Camera compatibility evidence](install/CAMERA_COMPATIBILITY.md) | The evidence behind that matrix, and how to extend it. |
| [Finding cameras](install/CAMERA_DISCOVERY.md) | Locating and checking a camera on the network. |
| [ATEM installation and handover](install/ATEM_INSTALLATION.md) | Installing, troubleshooting and handing over the ATEM integration. |
| [ATEM validation report](install/ATEM_VALIDATION_REPORT.md) | Template to complete once per ATEM installation. |
| [Soak test](install/SOAK_TEST.md) | A real-world day run before a paid deployment. |
| [Release checklist](install/RELEASE_CHECKLIST.md) | Checks before a release candidate or a customer update. |
| [Release readiness checklist](install/RELEASE_READINESS_CHECKLIST.md) | The human gate for calling a build demo-ready or customer-ready. |

## Lane 2: operating a hall

| Document | Use it for |
|---|---|
| [Operator guide](operate/OPERATOR_GUIDE.md) | Normal live operation, and the safety actions. |
| [Drawing the hall layout](operate/HALL_LAYOUT_EDITOR.md) | How a hall draws its own seats on the appliance, step by step, and how the application picks it up. |
| [Configuration guide](operate/CONFIGURATION_GUIDE.md) | YAML profiles, legacy migration and validation rules. |
| [Config schema](operate/CONFIG_SCHEMA.md) | Field-level reference for `config.yaml`. |
| [Known limitations](operate/KNOWN_LIMITATIONS.md) | What the product does not do yet, and the customer-readiness risks. |
| [Access roles](operate/ACCESS_ROLES.md) | Who may do what on an appliance. |
| [Incident classification](operate/INCIDENT_CLASSIFICATION.md) | How to classify a support incident, and what to record. |
| [Security incident response](operate/SECURITY_INCIDENT_RESPONSE.md) | What to do about a leaked secret, a compromised SSH key, a stolen Pi or sensitive support data. |
| [Black box schema](operate/BLACK_BOX_SCHEMA.md) | The flight-recorder events, their retention and their redaction. |
| [Camera self-test](operate/CAMERA_SELFTEST.md) | The camera and panel regression self-test. |
| [Camera command results](operate/CAMERA_COMMAND_RESULTS.md) | What a camera command reports back, and where its result stops. |
| [Stop dispatch](operate/STOP_DISPATCH.md) | How STOP is dispatched and who observes it. |
| [Setup wizard: closing](operate/WIZARD_CLOSE_BEHAVIOUR.md) | Closing the wizard while the application runs. |
| [Setup wizard: Next disabled](operate/WIZARD_DISABLED_NEXT.md) | Why Next is disabled, and what to do. |
| [Setup wizard: language](operate/WIZARD_LANGUAGE.md) | Wizard language handling. |
| [Setup wizard: timeout](operate/WIZARD_TIMEOUT.md) | What an unknown result means after a timeout. |
| [Startup gate](operate/STARTUP_GATE.md) | Splash, status and readiness states before the operator gets control. |
| [Privacy notes](operate/PRIVACY_NOTES.md) | What data the appliance holds, and why. |
| [Security notes](operate/SECURITY_NOTES.md) | Security guidance for development, deployment and support. |

## Lane 3: building on it

Contracts and decisions. Change these deliberately; several are release-blocking.

| Document | Use it for |
|---|---|
| [Architecture](build/ARCHITECTURE.md) | Layer rules, forbidden imports and legacy exceptions. |
| [Architecture decisions](build/ARCHITECTURE_DECISIONS.md) | The ADR entries: UI/hardware boundary, ApplicationController, SessionService, CameraPort, EventBus, data writes, CommandResult, startup idempotency. |
| [Project decisions](build/DECISIONS.md) | Product and architecture decisions that should not be re-argued. |
| [Lifecycle contract](build/LIFECYCLE_CONTRACT.md) | Startup and shutdown order, ownership, failure states and invariants. |
| [Concurrency policy](build/CONCURRENCY_POLICY.md) | Threading model and the runtime-state single source of truth. |
| [Command vs event policy](build/COMMAND_EVENT_POLICY.md) | When something is a command and when it is an event, with antipatterns. |
| [CALL/SET contract](build/CALL_SET_CONTRACT.md) | Unified CALL/SET behaviour across modes and hardware states. Release-blocking. |
| [Seat model contract](build/SEAT_MODEL_CONTRACT.md) | Seat fields, CameraTargetResolver and the legacy migration. |
| [Runtime path contract](build/RUNTIME_PATH_CONTRACT.md) | Canonical paths, ownership, permissions and legacy migration. |
| [Config policy](build/CONFIG_POLICY.md) | What is committed and what is site-local, and why. |
| [Candidate integrity](build/CANDIDATE_INTEGRITY.md) | How an update candidate archive is verified. |
| [Dependency pinning](build/DEPENDENCY_PINNING_POLICY.md) | Ranges, lock strategy, Dependabot and Pi install expectations. |
| [Branch protection](build/BRANCH_PROTECTION_POLICY.md) | Required rules, checks, reviews and hotfix handling on `main`. |
| [Release process](install/RELEASE_PROCESS.md) | Tagging, notes, evidence and rollback requirements. |
| [Definition of Ready](build/DEFINITION_OF_READY.md) | When implementation may start. |
| [Definition of Done](build/DEFINITION_OF_DONE.md) | When an issue or a PR is finished. |
| [SBOM scope](build/SBOM_SCOPE.md) | What the SBOM covers and where the gaps are. |
| [Third-party assets](build/THIRD_PARTY_ASSETS.md) | Provenance and licensing of bundled assets. |
| [Roadmap](build/ROADMAP.md) | MVP state, release-candidate QA and the next phases. |
| [Implementation plan](build/IMPLEMENTATION_PLAN.md) | The next implementation blocks and their dependencies. |
| [Web layout editor plan](build/WEB_LAYOUT_EDITOR_PLAN.md) | Staged delivery of the seat-layout editor. |
| [Config dialog split plan](build/CONFIG_DIALOG_SPLIT_PLAN.md) | How the configuration dialog is being split. |
| [ATEM manual integration plan](build/ATEM_MANUAL_INTEGRATION_PLAN.md) | Phase 1 ATEM scope, safety policy and validation gate. |
| [ATEM dependency decision](build/ATEM_DEPENDENCY_DECISION.md) | Dependency baseline, licence and distribution review. |
| [ATEM auto-preview design](build/ATEM_AUTOMATION_FUTURE.md) | Design only, for a future opt-in feature. Nothing is enabled. |
| [Hardening 2](build/HARDENING2.md) | Administrator store and preventive restore baseline. |
| [Project website](build/PAGES.md) | How the GitHub Pages site is built and published. |
| [Local VISCA regression](build/LOCAL_VISCA_REGRESSION.md) | The local VISCA regression peer. |
| [VISCA inquiry observations](build/VISCA_INQUIRY_VALIDATION.md) | Recorded exposure-inquiry behaviour. |

## Historical, superseded, or records

Kept because they are evidence of how something was decided. Do not use them as
instructions.

| Document | Status |
|---|---|
| [First supervised install (ES)](historical/INSTALL_TODAY_ES.md) | A record of one specific installation. Use the installation guide instead. |
| [MVP validation report](historical/MVP_VALIDATION_REPORT.md) | Hardware validation evidence for the MVP, not a statement about today's build. |
| [MVP dependency map](historical/MVP_DEPENDENCY_MAP.md) | Snapshot of the MVP issue graph. |
| [Issue blocks map](historical/ISSUE_BLOCKS_MAP.md) | Point-in-time snapshot of issue dependencies. |
| [Install copy failure tests](historical/INSTALL_COPY_FAILURE_TESTS.md) | A local failure matrix recorded during development. |

---

## Runtime entry points

| File | Use it for |
|---|---|
| [`runtime/cli.py`](../runtime/cli.py) | The `khptz` command line. |
| [`domain/supportability.py`](../domain/supportability.py) | `OperationResult` and the `CommandResult` bridge. |
| [`runtime/systemd/khptz-control.service`](../runtime/systemd/khptz-control.service) | The systemd unit. |
| [`runtime/installer/install.sh`](../runtime/installer/install.sh) | The installer. |
| [`runtime/installer/rollback.sh`](../runtime/installer/rollback.sh) | The rollback script. |

## Repository templates

| File | Use it for |
|---|---|
| [`CONTRIBUTING.md`](../CONTRIBUTING.md) | Development workflow and contribution rules. |
| [Pull request template](../.github/pull_request_template.md) | The review checklist. |
| [Bug report template](../.github/ISSUE_TEMPLATE/bug_report.md) | Reproducible bug reports. |
| [Technical task template](../.github/ISSUE_TEMPLATE/technical_task.md) | Focused technical task proposals. |

---

## Rules for this page

Use the smallest document that answers the question, and do not repeat the same
rule in several places unless the repetition is operationally necessary.

Every document in `docs/` appears on this page exactly once. A new document is
not finished until it is listed here, in the lane where a reader would look for
it. A document that has been overtaken moves to the historical group instead of
being deleted, so the evidence survives without misleading anyone.
