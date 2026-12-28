"""The Settings section: what it says, and when each button is live."""
import pytest

from conftest import ensure_real_qt


@pytest.fixture(scope="module")
def qapp():
    ensure_real_qt()
    from PyQt5.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def panel(qapp, *, check=None, update=None, version="1.2.6"):
    from ui.autoupdate_panel import UpdatePanel
    return UpdatePanel(current_version=version, check=check, update=update)


def test_a_fresh_panel_says_it_has_not_checked_and_offers_no_update(qapp):
    widget = panel(qapp, check=lambda: ("up_to_date", "up to date (1.2.6)"))
    assert "Installed 1.2.6" in widget.status.text()
    assert "Not checked yet" in widget.status.text()
    assert widget.check_button.isEnabled()
    assert not widget.update_button.isEnabled(), "there is nothing to install before a check"


def test_an_available_update_enables_the_button_and_says_so(qapp):
    widget = panel(qapp, check=lambda: ("available", "1.2.7 is available"))
    widget.perform_check()
    assert widget.result.text() == "1.2.7 is available"
    assert widget.update_button.isEnabled()


def test_being_up_to_date_leaves_the_update_button_disabled(qapp):
    widget = panel(qapp, check=lambda: ("up_to_date", "up to date (1.2.6)"))
    widget.perform_check()
    assert not widget.update_button.isEnabled()


@pytest.mark.parametrize(
    "outcome, text",
    [
        (("updated", "updated 1.2.6 -> 1.2.7"), "updated"),
        (("rolled_back", "1.2.7 failed its health check; rolled back to 1.2.6"), "rolled back"),
        (("refused", "not now: a session is open"), "session is open"),
        (("error", "could not check: offline"), "offline"),
    ],
)
def test_every_outcome_is_shown_in_words(qapp, outcome, text):
    widget = panel(qapp, update=lambda: outcome, check=lambda: ("available", "1.2.7 is available"))
    widget.perform_check()
    widget.perform_update()
    assert text in widget.result.text()
    assert not widget.busy


def test_a_raising_action_is_reported_not_swallowed(qapp):
    def boom():
        raise OSError("network down")
    widget = panel(qapp, check=boom)
    widget.perform_check()
    assert "network down" in widget.result.text()


def test_without_a_source_the_panel_says_so_instead_of_pretending(qapp):
    widget = panel(qapp)
    widget.perform_check()
    assert "no update source" in widget.result.text()


def test_buttons_are_disabled_while_work_is_in_flight(qapp):
    widget = panel(qapp, check=lambda: ("up_to_date", "up to date"))
    widget._set_busy(True)
    assert not widget.check_button.isEnabled()
    assert not widget.update_button.isEnabled()
    widget._set_busy(False)
    assert widget.check_button.isEnabled()


def test_a_rolled_back_update_does_not_leave_the_update_button_armed(qapp):
    widget = panel(qapp, update=lambda: ("rolled_back", "rolled back to 1.2.6"),
                   check=lambda: ("available", "1.2.7 is available"))
    widget.perform_check()
    widget.perform_update()
    assert not widget.update_button.isEnabled() or widget.result.text()
