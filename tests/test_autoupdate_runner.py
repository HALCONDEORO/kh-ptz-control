"""The auto-update cycle: happy path, and both ways it can go wrong."""
from pathlib import Path

import pytest

from application.autoupdate import PINNED_REPO, ApplianceState, Refused, Release
from application.autoupdate_runner import Runner, rollback_target

GOOD_SHA = "ab" * 32


class World:
    """A fake appliance: records what the cycle did, in order."""

    def __init__(self, *, releases=None, ancestry=True, digest=GOOD_SHA,
                 backup_raises=False, deploy_raises=False, health=True,
                 rollback_raises=False, state=None, current="1.2.6"):
        self.releases = releases if releases is not None else [self.release("v1.2.7")]
        self.ancestry = ancestry
        self.digest = digest
        self.backup_raises = backup_raises
        self.deploy_raises = deploy_raises
        self.health_ok = health
        self.rollback_raises = rollback_raises
        self.state_value = state or ApplianceState(seconds_since_operator_activity=3600)
        self.current = current
        self.calls = []
        self.recorded = []
        self.logs = []
        self.rolled_back_to = None

    @staticmethod
    def release(tag, **kwargs):
        return Release(
            tag=tag, draft=kwargs.get("draft", False),
            prerelease=kwargs.get("prerelease", False),
            repo=kwargs.get("repo", PINNED_REPO),
            tag_commit=kwargs.get("commit", "c0ffee"),
            archive_sha256=kwargs.get("sha", GOOD_SHA),
            archive_url=kwargs.get("url", "https://example.invalid/a.tar.gz"),
        )

    # collaborators
    def fetch_releases(self):
        self.calls.append("fetch_releases")
        return list(self.releases)

    def fetch_ancestry(self, tag):
        return self.ancestry

    def download(self, candidate, workdir):
        self.calls.append("download")
        return Path("/tmp/archive.tar.gz")

    def sha256(self, path):
        return self.digest

    def backup(self):
        self.calls.append("backup")
        if self.backup_raises:
            raise OSError("disk full")

    def deploy(self, archive):
        self.calls.append("deploy")
        if self.deploy_raises:
            raise OSError("installer exited 30")

    def health(self):
        self.calls.append("health")
        return self.health_ok

    def rollback(self, previous):
        self.calls.append("rollback")
        if self.rollback_raises:
            raise OSError("rollback script missing")
        self.rolled_back_to = previous

    def current_version(self):
        return self.current

    def state(self):
        return self.state_value

    def record(self, payload):
        self.recorded.append(payload)

    def log(self, message):
        self.logs.append(message)

    def runner(self):
        return Runner(
            fetch_releases=self.fetch_releases,
            fetch_ancestry=self.fetch_ancestry,
            download=self.download,
            sha256=self.sha256,
            backup=self.backup,
            deploy=self.deploy,
            health=self.health,
            rollback=self.rollback,
            current_version=self.current_version,
            state=self.state,
            record=self.record,
            log=self.log,
            workdir=Path("/tmp"),
        )


def test_a_good_release_is_installed_in_order():
    world = World()
    outcome = world.runner().run()
    assert outcome.status == "updated"
    assert outcome.candidate.tag == "v1.2.7"
    assert world.calls == ["fetch_releases", "download", "backup", "deploy", "health"]
    assert world.recorded and world.recorded[0]["status"] == "updated"


def test_nothing_happens_when_a_session_is_open():
    world = World(state=ApplianceState(session_active=True))
    outcome = world.runner().run()
    assert outcome.status == "refused"
    assert "session" in outcome.reasons[0]
    assert world.calls == []


def test_an_up_to_date_appliance_does_not_touch_anything():
    world = World(releases=[World.release("v1.2.6")])
    outcome = world.runner().run()
    assert outcome.status == "up_to_date"
    assert world.calls == ["fetch_releases"]


def test_a_wrong_digest_is_refused_before_anything_is_unpacked():
    world = World(digest="cd" * 32)
    outcome = world.runner().run()
    assert outcome.status == "refused"
    assert "digest" in outcome.reasons[0]
    assert "backup" not in world.calls
    assert "deploy" not in world.calls


def test_a_failed_backup_changes_nothing():
    world = World(backup_raises=True)
    outcome = world.runner().run()
    assert outcome.status == "refused"
    assert "backup failed" in outcome.reasons[0]
    assert "deploy" not in world.calls
    assert "rollback" not in world.calls


def test_a_failed_install_rolls_back_to_the_previous_version():
    world = World(deploy_raises=True)
    outcome = world.runner().run()
    assert outcome.status == "rolled_back"
    assert outcome.rolled_back is True
    assert world.rolled_back_to == "1.2.6"
    assert world.calls[-1] == "rollback"


def test_a_failed_health_check_rolls_back():
    world = World(health=False)
    outcome = world.runner().run()
    assert outcome.status == "rolled_back"
    assert world.rolled_back_to == "1.2.6"
    assert world.calls == ["fetch_releases", "download", "backup", "deploy", "health", "rollback"]


def test_a_health_check_that_raises_is_treated_as_unhealthy():
    world = World()

    def boom():
        raise RuntimeError("doctor crashed")
    world.health = boom
    outcome = world.runner().run()
    assert outcome.status == "rolled_back"
    assert world.rolled_back_to == "1.2.6"


def test_a_failed_rollback_is_reported_and_not_hidden():
    world = World(health=False, rollback_raises=True)
    outcome = world.runner().run()
    assert outcome.status == "rollback_failed"
    assert "rollback failed" in outcome.reasons[-1]
    assert world.recorded[0]["status"] == "rollback_failed"


def test_the_outcome_is_recorded_even_when_recording_fails():
    world = World()

    def broken_record(payload):
        raise OSError("read-only fs")
    world.record = broken_record
    outcome = world.runner().run()
    assert outcome.status == "updated"
    assert any("could not record" in line for line in world.logs)


@pytest.mark.parametrize("installed, previous", [("v1.2.6", ""), ("v1.2.6", None), ("v1.2.6", "v1.2.6")])
def test_without_a_way_back_the_update_is_refused(installed, previous):
    with pytest.raises(Refused):
        rollback_target(installed, previous)


def test_the_rollback_target_is_the_recorded_previous_ref():
    assert rollback_target("v1.2.7", "v1.2.6") == "v1.2.6"
