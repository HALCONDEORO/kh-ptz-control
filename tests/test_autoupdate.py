"""The auto-update rules: what may be installed, and when it is safe to try."""
import pytest

from application.autoupdate import (
    PINNED_REPO,
    ApplianceState,
    Candidate,
    Refused,
    Release,
    UpdateOutcome,
    Version,
    gate,
    select_candidate,
    summarise,
    verify_archive,
)


def release(tag, *, commit="c0ffee", sha="AB" * 32, url="https://example.invalid/a.tar.gz",
            draft=False, prerelease=False, repo=PINNED_REPO):
    return Release(
        tag=tag,
        draft=draft,
        prerelease=prerelease,
        repo=repo,
        tag_commit=commit,
        archive_sha256=sha,
        archive_url=url,
    )


# ── versions ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("text", ["v1.2.6", " v1.2.6 ", "v10.0.0"])
def test_plain_semver_tags_parse(text):
    assert Version.parse_tag(text) is not None


@pytest.mark.parametrize("text", ["1.2.6", "1.2.7", " 1.2.7 "])
def test_the_installed_version_may_omit_the_v(text):
    assert Version.parse(text) is not None


@pytest.mark.parametrize(
    "text",
    ["1.2.6", "v1.2", "v1.2.6-rc1", "v1.2.6+build", "main", "release/v1.2.6", ""],
)
def test_anything_but_a_plain_tag_is_refused(text):
    # A pre-release suffix or a branch name is exactly what an attacker would
    # push; none of them may ever become a version.
    assert Version.parse_tag(text) is None


def test_versions_order_numerically_not_lexically():
    assert Version.parse("v1.2.9") < Version.parse("v1.2.10")
    assert Version.parse("v1.9.0") < Version.parse("v1.10.0")


# ── candidate selection ─────────────────────────────────────────────────────

def test_newest_acceptable_release_wins():
    releases = [release("v1.2.7"), release("v1.3.0"), release("v1.2.8")]
    candidate = select_candidate(
        releases, current="1.2.6",
        tag_is_ancestor_of_branch={"v1.2.7": True, "v1.3.0": True, "v1.2.8": True},
    )
    assert candidate.tag == "v1.3.0"
    assert candidate.archive_sha256 == ("ab" * 32)


@pytest.mark.parametrize(
    "bad",
    [
        release("v1.2.7", draft=True),
        release("v1.2.7", prerelease=True),
        release("v1.2.7", repo="someone-else/kh-ptz-control"),
        release("v1.2.7", commit=None),
        release("v1.2.7", sha=None),
        release("v1.2.7", url=None),
        release("v1.2.7-rc1"),
        release("v1.2.6"),          # not newer than what is installed
        release("v1.2.5"),          # older
    ],
)
def test_unacceptable_releases_are_skipped(bad):
    assert select_candidate([bad], current="1.2.6",
                            tag_is_ancestor_of_branch={bad.tag: True}) is None


def test_a_tag_whose_ancestry_is_unknown_or_false_is_refused():
    # "I could not verify it is on main" is not a yes.
    releases = [release("v1.2.7")]
    assert select_candidate(releases, current="1.2.6", tag_is_ancestor_of_branch={}) is None
    assert select_candidate(releases, current="1.2.6",
                            tag_is_ancestor_of_branch={"v1.2.7": False}) is None


def test_an_installed_version_that_is_not_a_tag_stops_everything():
    with pytest.raises(Refused):
        select_candidate([release("v1.2.7")], current="main",
                         tag_is_ancestor_of_branch={"v1.2.7": True})


# ── archive verification ────────────────────────────────────────────────────

def test_archive_digest_must_match_the_published_one():
    candidate = Candidate(Version(1, 2, 7), "v1.2.7", "c0ffee", "ab" * 32, "https://example.invalid/a")
    verify_archive("AB" * 32, candidate)          # case does not matter
    with pytest.raises(Refused):
        verify_archive("cd" * 32, candidate)
    with pytest.raises(Refused):
        verify_archive("", candidate)


# ── the moment ──────────────────────────────────────────────────────────────

def test_a_quiet_appliance_may_update():
    gate(ApplianceState(seconds_since_operator_activity=3600))


@pytest.mark.parametrize(
    "state, expected",
    [
        (ApplianceState(disabled_by_operator=True), "switched off"),
        (ApplianceState(update_already_running=True), "already running"),
        (ApplianceState(session_active=True), "session is open"),
        (ApplianceState(queued_commands=3), "queued"),
        (ApplianceState(scheduled_session_now=True), "scheduled session"),
        (ApplianceState(doctor_blocking_failures=2), "blocking"),
        (ApplianceState(seconds_since_operator_activity=60), "in use"),
        (ApplianceState(free_disk_bytes=10, seconds_since_operator_activity=3600), "disk"),
    ],
)
def test_every_reason_to_wait_is_reported_in_words(state, expected):
    with pytest.raises(Refused) as excinfo:
        gate(state)
    assert expected in str(excinfo.value)


def test_a_session_open_beats_every_other_clear_signal():
    with pytest.raises(Refused) as excinfo:
        gate(ApplianceState(session_active=True, seconds_since_operator_activity=7200))
    assert "session" in str(excinfo.value)


# ── reporting ───────────────────────────────────────────────────────────────

def test_status_lines_say_what_happened():
    candidate = Candidate(Version(1, 2, 7), "v1.2.7", "c0ffee", "ab" * 32, "u")
    assert summarise(UpdateOutcome("up_to_date", previous_version="1.2.6")) == "up to date (1.2.6)"
    refused = UpdateOutcome("refused", previous_version="1.2.6", reasons=["a session is open"])
    assert summarise(refused) == "not now: a session is open"
    updated = UpdateOutcome("updated", candidate=candidate, previous_version="1.2.6")
    assert summarise(updated) == "updated 1.2.6 -> v1.2.7"
    rolled = UpdateOutcome("rolled_back", candidate=candidate, previous_version="1.2.6")
    assert "rolled back" in summarise(rolled)
